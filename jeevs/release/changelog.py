"""Changelog and release notes.

A structured changelog keyed by version, each with categorized entries
(``added`` / ``changed`` / ``fixed`` / ``security``). It renders to
Keep-a-Changelog Markdown and produces per-version release notes. The
changelog content is authored data — this module structures and renders it;
it never invents entries.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ReleaseEntry:
    version: str
    date: str
    added: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    fixed: tuple[str, ...] = ()
    security: tuple[str, ...] = ()

    def _sections(self) -> list[tuple[str, tuple[str, ...]]]:
        return [("Added", self.added), ("Changed", self.changed),
                ("Fixed", self.fixed), ("Security", self.security)]

    def render(self) -> str:
        lines = [f"## {self.version} — {self.date}"]
        for title, items in self._sections():
            if items:
                lines.append(f"\n### {title}")
                lines.extend(f"- {item}" for item in items)
        return "\n".join(lines) + "\n"


@dataclass(frozen=True, slots=True)
class Changelog:
    entries: tuple[ReleaseEntry, ...] = field(default_factory=tuple)

    def render(self) -> str:
        header = ("# Changelog\n\n"
                  "All notable changes to Jeevs are documented here. The "
                  "format follows Keep a Changelog and the project adheres to "
                  "Semantic Versioning.\n")
        return header + "\n" + "\n".join(e.render() for e in self.entries)

    def release_notes(self, version: str) -> str:
        for entry in self.entries:
            if entry.version == version:
                return entry.render()
        raise KeyError(f"no changelog entry for {version!r}")

    def latest(self) -> ReleaseEntry | None:
        return self.entries[0] if self.entries else None
