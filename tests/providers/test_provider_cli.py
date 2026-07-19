"""The `jeevs providers` command group — display without secrets."""

from __future__ import annotations

import pytest

from jeevs.cli import main


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from jeevs.providers import SUPPORTED_ENV_VARS
    for var in (*SUPPORTED_ENV_VARS, "JEEVS_PROVIDER"):
        monkeypatch.delenv(var, raising=False)


def test_providers_list_without_configuration(capsys: pytest.CaptureFixture
                                              ) -> None:
    assert main(["providers"]) == 0
    out = capsys.readouterr().out
    assert "No provider configured" in out
    assert "GROK_API_KEY" in out and "HUGGINGFACE_API_KEY" in out


def test_providers_current_without_configuration_exits_nonzero(
    capsys: pytest.CaptureFixture,
) -> None:
    assert main(["providers", "current"]) == 1
    assert "No provider configured" in capsys.readouterr().out


def test_providers_list_and_current_with_keys(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "sk-groq-super-secret")
    monkeypatch.setenv("MISTRAL_API_KEY", "sk-mistral-super-secret")
    monkeypatch.setenv("JEEVS_PROVIDER", "groq")

    assert main(["providers", "list"]) == 0
    out = capsys.readouterr().out
    assert "* groq" in out              # preferred marked current
    assert "mistral" in out
    assert "super-secret" not in out    # keys never rendered

    assert main(["providers", "current"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("groq — Groq")
    assert "failover chain: llama-3.3-70b-versatile -> mistral-large-latest" in out


def test_providers_switch_validates_and_guides(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "k")
    assert main(["providers", "switch", "groq"]) == 0
    out = capsys.readouterr().out
    assert "export JEEVS_PROVIDER=groq" in out

    assert main(["providers", "switch", "openai"]) == 1
    assert "not configured" in capsys.readouterr().out

    assert main(["providers", "switch"]) == 2  # missing argument


def test_providers_auto_shows_order(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k2")
    assert main(["providers", "auto", "--policy", "latency"]) == 0
    out = capsys.readouterr().out
    assert "automatic provider selection restored (policy: latency)" in out
    assert "deepseek" in out and "groq" in out
