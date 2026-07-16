# Jeevs Knowledge Tree

This directory is the knowledge system's primary root (`knowledge.
knowledge_dirs` in `jeevs.config.yaml`). Everything here is **curated,
versioned engineering knowledge**: reviewed before it enters, changed only by
diff, indexed into token-bounded chunks, and served to model calls through
the context engine. See `docs/subsystems/knowledge-system.md` for the
pipeline; this README covers the content itself.

## Layout

```
knowledge/
├── README.md        This file
├── dna/             Identity layer — who Jeevs is as an engineer
│   ├── engineering-dna.md            The traits every piece of work exhibits
│   ├── engineering-constitution.md   Inviolable articles + their enforcement
│   ├── coding-philosophy.md          How code is written
│   ├── architecture-philosophy.md    How systems are designed
│   └── decision-framework.md         How decisions get made and recorded
└── standards/       Rulebooks — concrete, checkable, per-domain rules
    ├── repository-standards.md       git-standards.md
    ├── review-standards.md           naming-standards.md
    ├── documentation-standards.md    testing-standards.md
    ├── python-standards.md           fastapi-standards.md
    ├── flutter-standards.md          database-standards.md
    ├── security-standards.md         performance-standards.md
    ├── prompt-standards.md           migration-standards.md
    └── release-standards.md
```

The two layers differ in kind, not just detail. **DNA** documents state
values and defaults — they resolve situations no rule anticipated.
**Standards** documents state rules — numbered, concrete, checkable in
review, and referenced by quality-gate criteria. When a standard is silent,
the DNA decides; when they conflict, the constitution wins (it says so
itself).

## Document metadata

Every document begins with YAML frontmatter the indexer parses:

```yaml
---
domain: software-engineering   # a KnowledgeDomain value (jeevs.knowledge)
authority: 0.9                 # ranking weight; see below
---
```

Authority assignments in this tree:

| Authority | Meaning | Used by |
|---|---|---|
| `1.0` | constitutional — outranks everything at equal relevance | `dna/` documents |
| `0.9` | installation standard | `standards/` documents |
| `≤ 0.5` | imported third-party reference | (none yet; future imports) |

## Rules for changing this tree

1. **Standards changes are reviewed like code** — they *are* code for the
   platform's behavior: once indexed, they steer every relevant model call.
2. **Numbered rules are stable identifiers.** Reviews and gate findings cite
   rules by id (e.g. `PY-7`); renumbering breaks citations, so new rules
   append and dead rules are marked *retired*, never reused.
3. **Every rule must be checkable.** If you cannot tell whether work
   violates it, it is philosophy — move it to `dna/` or cut it.
4. **Constitution changes follow its own amendment article** (see
   `dna/engineering-constitution.md`, Article XII).
