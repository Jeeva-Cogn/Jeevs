"""Unified tool framework — every external capability behind one contract.

A :class:`ToolAdapter` wraps a concrete operation set (a plugin provider, a
cloud client, a browser driver, an injected callable) and gives it the
uniform surface the platform requires of every tool: declared
**capabilities**, required **permissions**, **authentication** state,
**health**, structured **logging** (events on the bus), bounded **retry**,
and **timeouts**. The :class:`ToolRegistry` is where Prime-side code
selects tools automatically — by capability, permission grant, and health —
instead of naming implementations.

Honesty: an adapter whose transport or credentials were not provided
reports itself *unconfigured* — it is selectable-but-failing-closed, never
fake-healthy. The catalog (:data:`KNOWN_ADAPTERS`) declares the services
the platform integrates (GitHub … calendar) as construction recipes; a
recipe becomes a live adapter only when its real dependencies are injected.
"""

from jeevs.tools.adapters import (
    KNOWN_ADAPTERS,
    AdapterRecipe,
    callable_tool,
    cloud_tool,
    docker_tool,
    filesystem_tool,
    git_tool,
    python_toolchain_tool,
    shell_tool,
)
from jeevs.tools.browser import (
    BrowserDriver,
    BrowserSession,
    BrowserToolError,
    LocalHtmlBrowser,
    PageCheckRunner,
    browser_tool,
    load_playwright_driver,
)
from jeevs.tools.framework import (
    AuthState,
    ToolAdapter,
    ToolCall,
    ToolError,
    ToolHealth,
    ToolPermissionError,
    ToolRegistry,
    ToolSelectionError,
    ToolUnconfiguredError,
    grant,
)

__all__ = [
    "KNOWN_ADAPTERS",
    "AdapterRecipe",
    "AuthState",
    "BrowserDriver",
    "BrowserSession",
    "BrowserToolError",
    "LocalHtmlBrowser",
    "PageCheckRunner",
    "ToolAdapter",
    "ToolCall",
    "ToolError",
    "ToolHealth",
    "ToolPermissionError",
    "ToolRegistry",
    "ToolSelectionError",
    "ToolUnconfiguredError",
    "browser_tool",
    "callable_tool",
    "cloud_tool",
    "docker_tool",
    "filesystem_tool",
    "git_tool",
    "grant",
    "load_playwright_driver",
    "python_toolchain_tool",
    "shell_tool",
]
