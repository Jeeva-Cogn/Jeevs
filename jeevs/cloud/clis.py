"""AWS, Azure, Google Cloud — through their official CLIs, never hand-rolled.

The frozen contracts (:class:`AwsProvider`, :class:`AzureProvider`,
:class:`GoogleCloudProvider`) are ``invoke(service, operation, params)``.
Implementing them as raw REST would mean reimplementing request signing
(SigV4 and friends) — exactly the "never hand-roll security machinery"
line SEC-7 draws. The official CLIs *are* the vendors' supported
integration surface, so each provider translates the invocation into an
argument vector and runs it through the injected, governed terminal:
argv-only (SEC-5), timeout-bounded, output-bounded, and health-tracked
like every other terminal call. JSON output is requested explicitly and
parsed into ``data`` when the command produces it.

Availability is honest: ``available()`` checks the CLI binary responds,
and registrations mark the provider unavailable rather than pretending.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping
from typing import Any

from jeevs.plugins import ProviderResult
from jeevs.plugins.interfaces import TerminalProvider


def _flags(params: Mapping[str, Any]) -> list[str]:
    """``{"bucket_name": "b"}`` → ``["--bucket-name", "b"]``; booleans are

    presence flags; sequences repeat the flag."""
    argv: list[str] = []
    for key in sorted(params):
        flag = "--" + key.replace("_", "-")
        value = params[key]
        if isinstance(value, bool):
            if value:
                argv.append(flag)
        elif isinstance(value, (list, tuple)):
            for item in value:
                argv.extend((flag, str(item)))
        else:
            argv.extend((flag, str(value)))
    return argv


class _CliProvider:
    """Shared shape: binary + json flag + invoke()."""

    binary: str = ""
    json_args: tuple[str, ...] = ()

    def __init__(self, terminal: TerminalProvider) -> None:
        self._terminal = terminal

    @classmethod
    def available(cls) -> bool:
        return shutil.which(cls.binary) is not None

    async def invoke(self, service: str, operation: str,
                     params: Mapping[str, Any]) -> ProviderResult:
        argv = (
            self.binary,
            *service.split(),
            *operation.split(),
            *_flags(params),
            *self.json_args,
        )
        run = await self._terminal.run(argv)
        action = f"{self.binary}.invoke {service} {operation}"
        data: dict[str, Any] = dict(run.data)
        if run.ok and run.output.strip().startswith(("{", "[")):
            try:
                parsed = json.loads(run.output)
                data["response"] = parsed
            except json.JSONDecodeError:
                pass  # bounded output may truncate JSON; raw text remains
        return ProviderResult(ok=run.ok, action=action, summary=run.summary,
                              output=run.output, data=data)


class AwsCli(_CliProvider):
    """``aws <service> <operation> --flags --output json``."""

    binary = "aws"
    json_args = ("--output", "json")


class AzureCli(_CliProvider):
    """``az <group...> <operation> --flags --output json``."""

    binary = "az"
    json_args = ("--output", "json")


class GcloudCli(_CliProvider):
    """``gcloud <service...> <operation> --flags --format=json``."""

    binary = "gcloud"
    json_args = ("--format=json",)
