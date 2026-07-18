"""Repository context packing — the Repomix idea, on Jeevs's own architecture.

Packs a repository into a single, token-budgeted, LLM-ready bundle: it walks
the tree, skips caches/binaries/oversized files, redacts obvious secrets,
estimates tokens, enforces a budget (composing the frozen
:class:`jeevs.tokens.TokenBudget`), and emits a structured bundle with a
directory tree and a Python *code map* (the Graphify idea — imports and
top-level symbols per module). Nothing here is a new subsystem: it is a
composition tool over the token engine and the existing hashing.

The token count is an honest **approximation** (~4 chars/token). It is labelled
as such everywhere; no real BPE tokenizer is bundled, and no exact-token claim
is made.
"""

from __future__ import annotations

import ast
import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jeevs.security.crypto import sha256_hex
from jeevs.tokens import BudgetScope, TokenBudget

# Directories that never belong in an LLM context bundle.
_SKIP_DIRS = frozenset({
    ".git", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".venv", "venv", "node_modules", "dist", "build", ".eggs", ".idea",
    ".vscode", "htmlcov", ".jeevs",
})
_TEXT_SUFFIXES = frozenset({
    ".py", ".pyi", ".md", ".rst", ".txt", ".yaml", ".yml", ".toml", ".json",
    ".cfg", ".ini", ".tpl", ".sh", ".env.example", ".html", ".css", ".js",
    ".ts", ".sql", "",
})

# Obvious secrets to redact before a repo leaves the machine as context.
_PRIVATE_KEY = (r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----[\s\S]*?"
                r"-----END (?:RSA |EC )?PRIVATE KEY-----")
_GENERIC_SECRET = (r"""(?i)(?:api[_-]?key|secret|token|password)"""
                   r"""(\s*[=:]\s*)['"][A-Za-z0-9/+_\-]{16,}['"]""")
_SECRET_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(_PRIVATE_KEY),
    re.compile(_GENERIC_SECRET),
)
_REDACTION = "[REDACTED]"


def estimate_tokens(text: str) -> int:
    """Approximate token count (~4 chars/token). An estimate, not a tokenizer."""
    return (len(text) + 3) // 4


@dataclass(frozen=True, slots=True)
class PackOptions:
    include: tuple[str, ...] = ("*",)
    exclude: tuple[str, ...] = ()
    max_file_bytes: int = 256 * 1024
    token_budget: int = 100_000
    redact_secrets: bool = True
    skip_binary: bool = True


@dataclass(frozen=True, slots=True)
class PackedFile:
    path: str
    sha256: str
    tokens: int
    content: str
    redacted: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {"path": self.path, "sha256": self.sha256, "tokens": self.tokens,
                "redacted": self.redacted}


@dataclass(frozen=True, slots=True)
class SkippedFile:
    path: str
    reason: str


@dataclass(frozen=True, slots=True)
class ModuleMap:
    path: str
    imports: tuple[str, ...]
    symbols: tuple[str, ...]        # top-level defs/classes

    def as_dict(self) -> dict[str, Any]:
        return {"path": self.path, "imports": list(self.imports),
                "symbols": list(self.symbols)}


@dataclass(frozen=True, slots=True)
class RepositoryBundle:
    root: str
    files: tuple[PackedFile, ...]
    skipped: tuple[SkippedFile, ...]
    code_map: tuple[ModuleMap, ...]
    total_tokens: int
    budget_limit: int
    truncated: bool

    def tree(self) -> str:
        """A sorted directory tree of the packed files."""
        lines: list[str] = []
        for path in sorted(f.path for f in self.files):
            depth = path.count("/")
            lines.append("  " * depth + path.rsplit("/", 1)[-1])
        return "\n".join(lines)

    def as_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "total_tokens": self.total_tokens,
            "budget_limit": self.budget_limit,
            "truncated": self.truncated,
            "file_count": len(self.files),
            "skipped_count": len(self.skipped),
            "files": [f.as_dict() for f in self.files],
            "code_map": [m.as_dict() for m in self.code_map],
        }

    def render(self) -> str:
        """A single Repomix-style text bundle: header, tree, then each file."""
        out = [
            "# Repository Context Bundle",
            f"root: {self.root}",
            f"files: {len(self.files)}  approx_tokens: {self.total_tokens}"
            f"  budget: {self.budget_limit}"
            + ("  (TRUNCATED — budget reached)" if self.truncated else ""),
            "token counts are approximate (~4 chars/token), not exact BPE.",
            "",
            "## Directory tree",
            "```",
            self.tree(),
            "```",
            "",
            "## Files",
        ]
        for f in self.files:
            fence = "```" + (Path(f.path).suffix.lstrip(".") or "")
            note = "  (secrets redacted)" if f.redacted else ""
            out += [f"### {f.path}{note}", fence, f.content, "```", ""]
        return "\n".join(out) + "\n"


def _redact(text: str) -> tuple[str, bool]:
    redacted = False
    for pattern in _SECRET_PATTERNS:
        new_text, n = pattern.subn(_REDACTION, text)
        if n:
            redacted = True
            text = new_text
    return text, redacted


def _looks_binary(data: bytes) -> bool:
    return b"\x00" in data[:1024]


def _matches(rel: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(rel, p) for p in patterns)


def _code_map_for(rel: str, source: str) -> ModuleMap | None:
    if not rel.endswith(".py"):
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    imports: list[str] = []
    symbols: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imports.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append(node.name)
    return ModuleMap(path=rel, imports=tuple(dict.fromkeys(imports)),
                     symbols=tuple(symbols))


def pack_repository(root: Path, options: PackOptions | None = None
                    ) -> RepositoryBundle:
    """Walk ``root`` and produce a token-budgeted context bundle."""
    opts = options or PackOptions()
    root = root.resolve()
    budget = TokenBudget(scope=BudgetScope.SESSION, scope_id="contextpack",
                         limit=opts.token_budget)

    packed: list[PackedFile] = []
    skipped: list[SkippedFile] = []
    code_map: list[ModuleMap] = []
    truncated = False

    candidates = sorted(
        p for p in root.rglob("*")
        if p.is_file() and not any(part in _SKIP_DIRS for part in p.parts))

    for path in candidates:
        rel = path.relative_to(root).as_posix()
        if not _matches(rel, opts.include) or _matches(rel, opts.exclude):
            continue
        if path.suffix not in _TEXT_SUFFIXES and path.name not in {
                "Dockerfile", "Makefile", ".gitignore", ".gitattributes"}:
            skipped.append(SkippedFile(rel, "non-text extension"))
            continue
        try:
            raw = path.read_bytes()
        except OSError as exc:
            skipped.append(SkippedFile(rel, f"unreadable: {exc}"))
            continue
        if opts.skip_binary and _looks_binary(raw):
            skipped.append(SkippedFile(rel, "binary"))
            continue
        if len(raw) > opts.max_file_bytes:
            skipped.append(SkippedFile(rel, f"too large ({len(raw)} bytes)"))
            continue

        content = raw.decode("utf-8", errors="replace")
        redacted = False
        if opts.redact_secrets:
            content, redacted = _redact(content)

        tokens = estimate_tokens(content)
        if budget.spent + tokens > budget.limit:
            truncated = True
            skipped.append(SkippedFile(rel, "token budget reached"))
            continue
        budget.spent += tokens

        packed.append(PackedFile(path=rel, sha256=sha256_hex(raw),
                                 tokens=tokens, content=content,
                                 redacted=redacted))
        mod = _code_map_for(rel, content)
        if mod is not None:
            code_map.append(mod)

    return RepositoryBundle(
        root=str(root), files=tuple(packed), skipped=tuple(skipped),
        code_map=tuple(code_map), total_tokens=budget.spent,
        budget_limit=budget.limit, truncated=truncated)
