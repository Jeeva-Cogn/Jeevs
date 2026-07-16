"""Layered configuration loading.

Precedence, lowest to highest:

1. **Schema defaults** — every field in :mod:`jeevs.config.schema` has a
   working default; a bare checkout boots with no config file at all.
2. **Project file** — ``jeevs.config.yaml`` at the repository root; the
   committed, reviewed configuration of this Jeevs installation.
3. **Environment overrides** — ``JEEVS_<SECTION>__<FIELD>`` variables for
   per-deployment tweaks that must not be committed (double underscore
   separates section from field, e.g. ``JEEVS_TOKENS__SESSION_BUDGET=500000``).

The loader validates the merged result against :class:`JeevsConfig` and fails
the boot on any unknown key or type error — configuration problems must
surface at startup, never mid-workflow.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from jeevs.config.schema import JeevsConfig

DEFAULT_CONFIG_FILE = Path("jeevs.config.yaml")
ENV_PREFIX = "JEEVS_"


class ConfigError(RuntimeError):
    """Raised when the merged configuration fails validation."""


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a mapping at the top level")
    return data


def _env_overrides(environ: dict[str, str]) -> dict[str, Any]:
    """Translate JEEVS_SECTION__FIELD variables into a nested mapping.

    Values stay strings; pydantic coerces them to the field's declared type,
    so numeric and boolean overrides work without a custom parser.
    """
    overrides: dict[str, Any] = {}
    for key, value in environ.items():
        if not key.startswith(ENV_PREFIX) or "__" not in key:
            continue
        section, _, fieldname = key.removeprefix(ENV_PREFIX).partition("__")
        overrides.setdefault(section.lower(), {})[fieldname.lower()] = value
    return overrides


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(
    config_file: Path | None = None,
    environ: dict[str, str] | None = None,
) -> JeevsConfig:
    """Build the validated :class:`JeevsConfig` for this process.

    ``config_file`` defaults to ``jeevs.config.yaml`` in the working
    directory; a missing default file is fine (schema defaults apply), but an
    explicitly passed path that does not exist is an error.
    """
    env = dict(os.environ) if environ is None else environ

    file_data: dict[str, Any] = {}
    if config_file is not None:
        if not config_file.exists():
            raise ConfigError(f"config file not found: {config_file}")
        file_data = _load_yaml(config_file)
    elif DEFAULT_CONFIG_FILE.exists():
        file_data = _load_yaml(DEFAULT_CONFIG_FILE)

    merged = _deep_merge(file_data, _env_overrides(env))

    try:
        return JeevsConfig.model_validate(merged)
    except ValidationError as exc:
        raise ConfigError(f"invalid configuration: {exc}") from exc
