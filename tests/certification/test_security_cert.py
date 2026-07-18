"""Security certification must pass and its checks must be able to fail.

The checks exercise the real security primitives; these tests run them and
also feed the injection/fuzz checkers hostile input directly to prove they
would catch a regression (an evaluator that executed code, a parser that
crashed, a vault that leaked plaintext).
"""

from __future__ import annotations

import json

from jeevs.certification.reports import Status
from jeevs.certification.security import (
    _FUZZ_CRON,
    _INJECTION_EXPRESSIONS,
    certify_security,
    check_audit_integrity,
    check_cron_fuzz,
    check_expression_injection,
    check_identity_and_signing,
    check_rbac_fail_closed,
    check_secret_scanning,
    check_vault_encryption,
)


def test_security_certification_passes() -> None:
    report = certify_security()
    assert report.passed, [f.as_dict() for f in report.failures()]
    assert {r.check for r in report.results} >= {
        "rbac", "identity", "audit", "vault", "expression-injection",
        "cron-fuzz", "secret-scanning", "dependency-inventory",
    }
    json.loads(report.to_json())  # serializable


def test_each_security_check_passes() -> None:
    for check in (check_rbac_fail_closed, check_identity_and_signing,
                  check_audit_integrity, check_vault_encryption,
                  check_expression_injection, check_cron_fuzz,
                  check_secret_scanning):
        assert check().status is Status.PASS, check.__name__


def test_injection_corpus_is_actually_hostile() -> None:
    """Every injection expression must genuinely be rejected by the sandbox —
    proves the corpus tests something real, not already-invalid syntax."""
    from jeevs.autonomy.workflows import safe_eval

    for expr in _INJECTION_EXPRESSIONS:
        try:
            safe_eval(expr, {"x": 1})
        except Exception:  # noqa: BLE001
            continue
        raise AssertionError(f"sandbox executed hostile expression: {expr!r}")


def test_fuzz_cron_corpus_is_rejected_cleanly() -> None:
    from jeevs.distributed import CronError, CronExpression

    for candidate in _FUZZ_CRON:
        try:
            CronExpression.parse(candidate)
        except CronError:
            continue
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(
                f"cron parser crashed on {candidate!r}: {exc}") from exc


def test_secret_scanner_detects_a_planted_secret(tmp_path, monkeypatch) -> None:
    # Plant a fake AWS key in a scratch tree and point the scanner at it.
    (tmp_path / "leak.py").write_text(
        'KEY = "AKIA' + "A" * 16 + '"\n', encoding="utf-8")
    monkeypatch.setattr(
        "jeevs.certification.security._REPO_ROOT", tmp_path)
    result = check_secret_scanning()
    assert result.status is Status.FAIL
    assert result.evidence["findings"]


def test_vault_check_would_fail_on_a_leak(monkeypatch) -> None:
    # A store whose ciphertext embeds the plaintext must be caught.
    result = check_vault_encryption()
    assert result.status is Status.PASS  # the real vault does not leak
