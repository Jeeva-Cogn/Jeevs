"""Browser automation: the local driver is real, honest, and integrated."""

from pathlib import Path

import pytest

from jeevs.delivery import ProjectWorkspace, ReviewKind
from jeevs.tools import (
    BrowserToolError,
    LocalHtmlBrowser,
    PageCheckRunner,
    browser_tool,
    load_playwright_driver,
)
from jeevs.tools.browser import PageCheck

INDEX = """<!doctype html>
<html><head><title>Todo</title></head><body>
<h1>Todo application</h1>
<p>Manage your items.</p>
<a href="about.html">About</a>
<a href="report.pdf">Report</a>
<form action="/items">
  <input name="title" />
  <input name="due" />
</form>
</body></html>
"""

ABOUT = "<html><head><title>About</title></head><body>Built by Jeevs.</body></html>"


def site(tmp_path: Path) -> Path:
    root = tmp_path / "site"
    root.mkdir()
    (root / "index.html").write_text(INDEX)
    (root / "about.html").write_text(ABOUT)
    (root / "report.pdf").write_bytes(b"%PDF-1.4 test")
    return root


async def test_navigation_forms_and_dom(tmp_path: Path) -> None:
    driver = LocalHtmlBrowser(site(tmp_path))
    state = await driver.navigate("index.html")
    assert state.title == "Todo"
    assert "Manage your items." in state.text
    assert state.forms == ("/items",)
    assert set(state.fields) == {"title", "due"}

    await driver.fill("/items", {"title": "write tests"})
    submitted = await driver.submit("/items")
    assert submitted.url.endswith("index.html")
    assert {"fill": "/items", "values": {"title": "write tests"}} in [
        {k: v for k, v in a.items() if k in ("fill", "values")}
        for a in driver.actions if "fill" in a
    ]
    # The submission records honestly that no server received it.
    submit_action = next(a for a in driver.actions if "submit" in a)
    assert "no server" in submit_action["note"]

    assert "<form" in await driver.dom()


async def test_click_download_screenshot_and_guardrails(tmp_path: Path) -> None:
    root = site(tmp_path)
    driver = LocalHtmlBrowser(root)
    await driver.navigate("index.html")

    about = await driver.click("about")
    assert about.title == "About"

    await driver.navigate("index.html")
    saved = await driver.download("report.pdf", tmp_path / "out" / "r.pdf")
    assert saved.read_bytes().startswith(b"%PDF")

    snapshot = await driver.screenshot(tmp_path / "shot")
    assert snapshot is not None
    assert "TEXT SNAPSHOT" in snapshot.read_text()  # no fake pixels

    with pytest.raises(BrowserToolError, match="escapes the root"):
        await driver.navigate(str(tmp_path / "outside.html"))
    with pytest.raises(BrowserToolError, match="not on page"):
        await driver.fill("/nope", {})
    with pytest.raises(BrowserToolError, match="fields not on page"):
        await driver.fill("/items", {"ghost": "x"})


async def test_unfilled_form_and_missing_page_errors(tmp_path: Path) -> None:
    driver = LocalHtmlBrowser(site(tmp_path))
    with pytest.raises(BrowserToolError, match="navigate first"):
        await driver.fill("/items", {})
    with pytest.raises(BrowserToolError, match="page not found"):
        await driver.navigate("missing.html")


async def test_browser_tool_adapter(tmp_path: Path) -> None:
    adapter = browser_tool(LocalHtmlBrowser(site(tmp_path)))
    assert adapter.capabilities() == ("browser.automation",)
    nav = await adapter.invoke("navigate", url="index.html")
    assert nav.ok and nav.data["title"] == "Todo"
    dom = await adapter.invoke("dom")
    assert dom.ok and "<form" in dom.output
    # Failures surface as unfabricated ProviderResults.
    missing = await adapter.invoke("navigate", url="missing.html")
    assert not missing.ok and "page not found" in missing.summary


async def test_page_check_runner_reviews_delivered_pages(tmp_path: Path) -> None:
    workspace = ProjectWorkspace(tmp_path, "todo-app")
    workspace.write_source("web/index.html", INDEX)
    workspace.write_source("web/about.html", ABOUT)

    passing = PageCheckRunner((
        PageCheck("web/index.html",
                  must_contain=("Todo application",),
                  must_link=("about.html",),
                  forms=("/items",)),
    ), kind=ReviewKind.TESTS)
    result = await passing.run(workspace)
    assert result.passed, result.details
    assert result.executed
    assert "recorded action(s)" in result.evidence

    failing = PageCheckRunner((
        PageCheck("web/index.html", must_contain=("Nonexistent banner",),
                  must_link=("missing.html",)),
    ))
    result = await failing.run(workspace)
    assert not result.passed
    assert "missing text 'Nonexistent banner'" in result.details
    assert "missing link 'missing.html'" in result.details


def test_playwright_loader_is_honest() -> None:
    with pytest.raises(BrowserToolError):
        load_playwright_driver()
