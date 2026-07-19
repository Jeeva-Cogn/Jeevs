"""Browser automation — a driver seam with an honest local implementation.

:class:`BrowserDriver` is the protocol: navigation, form filling, clicks,
downloads/uploads, screenshots, DOM inspection, and script steps. Two
implementations:

- :class:`LocalHtmlBrowser` — a real, dependency-free automaton over local
  HTML files: it genuinely parses the page (stdlib ``html.parser``),
  resolves links, records form fills and submissions, and "downloads" by
  copying referenced local files. It is exactly what it says — static local
  automation — and it is what delivery self-review uses to exercise the web
  artifacts a delivery produced. It does not execute JavaScript and says so.
- A Playwright driver, loaded by :func:`load_playwright_driver` **only if
  the optional dependency is installed**. Jeevs never pretends a real
  browser exists when it does not: without Playwright the loader raises
  with the install instruction.

:class:`PageCheckRunner` integrates automation with Delivery as a
:class:`~jeevs.delivery.review.ReviewRunner`: a declarative script runs
against the workspace's web files and its real step results are the review
evidence. :func:`browser_tool` exposes any driver through the unified tool
contract (capabilities, permissions, health, retry, timeouts).
"""

from __future__ import annotations

import shutil
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol

from jeevs.delivery.review import ReviewKind, ReviewResult
from jeevs.delivery.workspace import ProjectWorkspace
from jeevs.events import EventBus
from jeevs.plugins import ProviderResult
from jeevs.tools.framework import ToolAdapter, ToolCall


class BrowserToolError(RuntimeError):
    """A browser step could not be performed (and why)."""


@dataclass(slots=True)
class PageState:
    """What the driver currently sees."""

    url: str
    title: str
    text: str
    links: tuple[str, ...]
    forms: tuple[str, ...]          # form identifiers (action or index)
    fields: tuple[str, ...]         # input/textarea/select names


class BrowserDriver(Protocol):
    """The automation contract. Implementations must never fabricate page
    state: every accessor reflects a page actually loaded."""

    async def navigate(self, url: str) -> PageState: ...

    async def fill(self, form: str, values: dict[str, str]) -> None: ...

    async def submit(self, form: str) -> PageState: ...

    async def click(self, link_text_or_href: str) -> PageState: ...

    async def download(self, href: str, destination: Path) -> Path: ...

    async def screenshot(self, destination: Path) -> Path | None:
        """A real screenshot, or ``None`` when the driver cannot produce
        one (the local driver writes a text snapshot instead)."""
        ...

    async def dom(self) -> str: ...


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self._in_title = False
        self.text_parts: list[str] = []
        self.links: list[str] = []
        self.forms: list[str] = []
        self.fields: list[str] = []
        self._form_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]
                        ) -> None:
        attr = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "a" and attr.get("href"):
            self.links.append(str(attr["href"]))
        elif tag == "form":
            self.forms.append(str(attr.get("action") or f"#form{self._form_count}"))
            self._form_count += 1
        elif tag in ("input", "textarea", "select") and attr.get("name"):
            self.fields.append(str(attr["name"]))

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif data.strip():
            self.text_parts.append(data.strip())


class LocalHtmlBrowser:
    """Static automation over local HTML files — honest and dependency-free.

    ``navigate`` accepts a path (absolute, or relative to ``root``). Form
    fills and submissions are recorded as real state transitions in
    ``actions`` (there is no server to receive them — this driver tests
    the pages a delivery produced, not a running deployment). JavaScript
    is not executed; pages requiring it should be driven by the Playwright
    driver instead.
    """

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.actions: list[dict[str, Any]] = []
        self._current: Path | None = None
        self._state: PageState | None = None
        self._pending: dict[str, dict[str, str]] = {}

    async def navigate(self, url: str) -> PageState:
        path = Path(url)
        if not path.is_absolute():
            path = (self.root / url).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise BrowserToolError(f"navigation escapes the root: {url!r}")
        if not path.exists():
            raise BrowserToolError(f"page not found: {url!r}")
        html = path.read_text(encoding="utf-8", errors="replace")
        parser = _PageParser()
        parser.feed(html)
        self._current = path
        self._state = PageState(
            url=str(path), title=parser.title.strip(),
            text=" ".join(parser.text_parts),
            links=tuple(parser.links), forms=tuple(parser.forms),
            fields=tuple(parser.fields),
        )
        self.actions.append({"navigate": str(path)})
        return self._state

    def _require_page(self) -> PageState:
        if self._state is None:
            raise BrowserToolError("no page loaded; navigate first")
        return self._state

    async def fill(self, form: str, values: dict[str, str]) -> None:
        state = self._require_page()
        if form not in state.forms:
            raise BrowserToolError(
                f"form {form!r} not on page; forms: {list(state.forms)}"
            )
        unknown = sorted(set(values) - set(state.fields))
        if unknown:
            raise BrowserToolError(
                f"fields not on page: {unknown}; fields: {list(state.fields)}"
            )
        self._pending.setdefault(form, {}).update(values)
        self.actions.append({"fill": form, "values": dict(values)})

    async def submit(self, form: str) -> PageState:
        state = self._require_page()
        if form not in state.forms:
            raise BrowserToolError(f"form {form!r} not on page")
        self.actions.append({
            "submit": form, "values": self._pending.pop(form, {}),
            "note": "recorded only — static driver has no server to receive it",
        })
        return state

    async def click(self, link_text_or_href: str) -> PageState:
        state = self._require_page()
        target = next(
            (href for href in state.links if link_text_or_href in href), None
        )
        if target is None:
            raise BrowserToolError(
                f"no link matching {link_text_or_href!r}; links: {list(state.links)}"
            )
        if target.startswith(("http://", "https://", "mailto:")):
            raise BrowserToolError(
                f"link {target!r} leaves the local tree; the static driver "
                "does not fetch the network"
            )
        assert self._current is not None
        return await self.navigate(str((self._current.parent / target).resolve()))

    async def download(self, href: str, destination: Path) -> Path:
        self._require_page()
        assert self._current is not None
        source = (self._current.parent / href).resolve()
        if not source.is_relative_to(self.root.resolve()):
            raise BrowserToolError(f"download escapes the root: {href!r}")
        if not source.exists():
            raise BrowserToolError(f"download target missing: {href!r}")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        self.actions.append({"download": href, "to": str(destination)})
        return destination

    async def screenshot(self, destination: Path) -> Path | None:
        """No pixels without a real browser: writes an honest text snapshot
        (title, text, links) and returns its path."""
        state = self._require_page()
        destination = Path(destination).with_suffix(".txt")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            f"TEXT SNAPSHOT (no rendering engine)\nurl: {state.url}\n"
            f"title: {state.title}\n\n{state.text}\n\nlinks: "
            + ", ".join(state.links) + "\n",
            encoding="utf-8",
        )
        self.actions.append({"screenshot": str(destination),
                             "kind": "text-snapshot"})
        return destination

    async def dom(self) -> str:
        self._require_page()
        assert self._current is not None
        return self._current.read_text(encoding="utf-8", errors="replace")


def load_playwright_driver(**launch_kwargs: Any) -> Any:
    """Return the Playwright-backed driver class, or raise honestly.

    Kept as a loader so the platform never claims real-browser capability
    based on an import that would fail at use time."""
    try:
        import playwright  # type: ignore[import-not-found]  # noqa: F401
    except ImportError as exc:
        raise BrowserToolError(
            "Playwright is not installed; run `pip install playwright && "
            "playwright install chromium` to enable real-browser automation. "
            "The LocalHtmlBrowser remains available for local pages."
        ) from exc
    raise BrowserToolError(
        "Playwright is installed, but the bundled driver adapter has not "
        "been implemented in this build; drive Playwright directly or "
        "contribute the adapter. (Named gap — not a silent fallback.)"
    )


# -- delivery integration ----------------------------------------------------

@dataclass(frozen=True, slots=True)
class PageCheck:
    """One declarative page assertion for the review runner."""

    page: str                            # path relative to src/
    must_contain: tuple[str, ...] = ()   # substrings of visible text/title
    must_link: tuple[str, ...] = ()      # hrefs that must exist AND resolve
    forms: tuple[str, ...] = ()          # form identifiers that must exist


class PageCheckRunner:
    """Delivery review runner driving the browser over workspace pages."""

    kind = ReviewKind.ARCHITECTURE  # reviews structure of the delivered UI

    def __init__(self, checks: tuple[PageCheck, ...],
                 kind: ReviewKind = ReviewKind.ARCHITECTURE) -> None:
        self.kind = kind
        self._checks = checks

    async def run(self, workspace: ProjectWorkspace) -> ReviewResult:
        started = time.monotonic()
        driver = LocalHtmlBrowser(workspace.src)
        problems: list[str] = []
        for check in self._checks:
            try:
                state = await driver.navigate(check.page)
            except BrowserToolError as exc:
                problems.append(str(exc))
                continue
            visible = f"{state.title} {state.text}"
            problems.extend(
                f"{check.page}: missing text {needle!r}"
                for needle in check.must_contain if needle not in visible
            )
            for href in check.must_link:
                if not any(href in link for link in state.links):
                    problems.append(f"{check.page}: missing link {href!r}")
                    continue
                try:
                    await driver.click(href)
                    await driver.navigate(check.page)
                except BrowserToolError as exc:
                    problems.append(f"{check.page}: link {href!r} broken: {exc}")
            problems.extend(
                f"{check.page}: missing form {form!r}"
                for form in check.forms if form not in state.forms
            )
        executed = bool(self._checks)
        return ReviewResult(
            kind=self.kind,
            passed=executed and not problems,
            executed=executed,
            summary=(f"{len(self._checks)} page check(s), "
                     f"{len(problems)} problem(s)"),
            details="\n".join(problems),
            evidence=(f"LocalHtmlBrowser over src/: "
                      f"{len(driver.actions)} recorded action(s)"),
            duration_seconds=time.monotonic() - started,
        )


def browser_tool(driver: BrowserDriver, *, name: str = "browser",
                 bus: EventBus | None = None) -> ToolAdapter:
    """Any driver behind the unified tool contract."""

    async def op_navigate(url: str) -> ProviderResult:
        state = await driver.navigate(url)
        return ProviderResult(
            ok=True, action=f"browser.navigate {url}",
            summary=f"loaded {state.title or state.url}",
            data={"title": state.title, "links": list(state.links),
                  "forms": list(state.forms), "fields": list(state.fields)},
        )

    async def op_fill(form: str, values: dict[str, str]) -> ProviderResult:
        await driver.fill(form, values)
        return ProviderResult(ok=True, action=f"browser.fill {form}",
                              summary=f"filled {len(values)} field(s)")

    async def op_submit(form: str) -> ProviderResult:
        state = await driver.submit(form)
        return ProviderResult(ok=True, action=f"browser.submit {form}",
                              summary=f"submitted on {state.url}")

    async def op_click(target: str) -> ProviderResult:
        state = await driver.click(target)
        return ProviderResult(ok=True, action=f"browser.click {target}",
                              summary=f"now at {state.url}")

    async def op_download(href: str, destination: str) -> ProviderResult:
        path = await driver.download(href, Path(destination))
        return ProviderResult(ok=True, action=f"browser.download {href}",
                              summary=f"saved to {path}")

    async def op_screenshot(destination: str) -> ProviderResult:
        path = await driver.screenshot(Path(destination))
        return ProviderResult(
            ok=path is not None, action="browser.screenshot",
            summary=str(path) if path else "driver cannot screenshot",
        )

    async def op_dom() -> ProviderResult:
        html = await driver.dom()
        return ProviderResult(ok=True, action="browser.dom",
                              summary=f"{len(html)} chars", output=html[:4000])

    return ToolAdapter(
        name,
        (
            ToolCall("navigate", "browser.automation", "browser:drive",
                     op_navigate, timeout_seconds=30),
            ToolCall("fill", "browser.automation", "browser:drive",
                     op_fill, timeout_seconds=30),
            ToolCall("submit", "browser.automation", "browser:drive",
                     op_submit, timeout_seconds=30),
            ToolCall("click", "browser.automation", "browser:drive",
                     op_click, timeout_seconds=30),
            ToolCall("download", "browser.automation", "browser:drive",
                     op_download, timeout_seconds=60),
            ToolCall("screenshot", "browser.automation", "browser:drive",
                     op_screenshot, timeout_seconds=30),
            ToolCall("dom", "browser.automation", "browser:drive",
                     op_dom, timeout_seconds=30),
        ),
        granted_permissions=frozenset({"browser:drive"}),
        bus=bus,
        description=f"browser automation via {type(driver).__name__}",
    )


@dataclass(frozen=True, slots=True)
class BrowserSession:
    """A recorded automation run: the driver plus what it did."""

    driver: LocalHtmlBrowser
    script: tuple[dict[str, Any], ...] = field(default=())

    def transcript(self) -> tuple[dict[str, Any], ...]:
        return tuple(self.driver.actions)
