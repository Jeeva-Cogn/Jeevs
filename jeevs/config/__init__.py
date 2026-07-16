"""Configuration system — layered, typed, fail-fast.

Public contract: :class:`JeevsConfig` (the schema), :func:`load_config`
(the loader), and :class:`ConfigError`.
See ``docs/subsystems/configuration.md`` for the full design.
"""

from jeevs.config.loader import DEFAULT_CONFIG_FILE, ConfigError, load_config
from jeevs.config.schema import JeevsConfig

__all__ = ["DEFAULT_CONFIG_FILE", "ConfigError", "JeevsConfig", "load_config"]
