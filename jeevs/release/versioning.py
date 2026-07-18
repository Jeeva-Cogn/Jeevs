"""Semantic versioning for release engineering.

A tiny, dependency-free SemVer with an optional pre-release tag (``1.0.0-rc1``)
and the bump operations a release process needs. The package's own version
lives in :data:`jeevs.__version__`; this module parses, compares, and bumps
it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_SEMVER = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre>[0-9A-Za-z.-]+))?$")


class VersionError(ValueError):
    """Malformed version string."""


@dataclass(frozen=True, slots=True)
class Version:
    major: int
    minor: int
    patch: int
    pre: str = ""            # "" means a final release; sorts *after* any pre

    @classmethod
    def parse(cls, text: str) -> Version:
        match = _SEMVER.match(text.strip())
        if not match:
            raise VersionError(f"invalid version {text!r}")
        return cls(int(match["major"]), int(match["minor"]),
                   int(match["patch"]), match["pre"] or "")

    def __str__(self) -> str:
        base = f"{self.major}.{self.minor}.{self.patch}"
        return f"{base}-{self.pre}" if self.pre else base

    @property
    def is_prerelease(self) -> bool:
        return bool(self.pre)

    @property
    def is_release_candidate(self) -> bool:
        return self.pre.startswith("rc")

    def bump_major(self) -> Version:
        return Version(self.major + 1, 0, 0)

    def bump_minor(self) -> Version:
        return Version(self.major, self.minor + 1, 0)

    def bump_patch(self) -> Version:
        return Version(self.major, self.minor, self.patch + 1)

    def with_pre(self, pre: str) -> Version:
        return Version(self.major, self.minor, self.patch, pre)

    def finalize(self) -> Version:
        """Drop the pre-release tag, promoting an rc to its final release."""
        return Version(self.major, self.minor, self.patch)

    def _sort_key(self) -> tuple[int, int, int, int, str]:
        # A final release (no pre) sorts after every pre-release of the same
        # major.minor.patch — hence the 1/0 flag.
        return (self.major, self.minor, self.patch, 1 if not self.pre else 0,
                self.pre)


def precedes(a: str, b: str) -> bool:
    """True iff version ``a`` releases before version ``b``."""
    return Version.parse(a)._sort_key() < Version.parse(b)._sort_key()


def current_version() -> Version:
    from jeevs import __version__
    return Version.parse(__version__)
