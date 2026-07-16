# Knowledge System

**Package:** `jeevs/knowledge/` · **Boot position:** 8th — after memory,
before context (knowledge registers as a context source).

## Purpose

Knowledge is what the OS was **given to study**: curated, versioned reference
material a human deliberately placed under a knowledge root — framework
guides, internal conventions, API references, architecture decision records.
It is distinct from memory (what the OS **learned by working**) in
provenance, trust, and lifecycle: knowledge is reviewed before it enters and
updated by editing files under version control; memory is automatic and
per-installation. Keeping them separate means a bad experience can never
corrupt a curated standard, and a stale document can be fixed with a diff.

## Domains

Every document is tagged with one `KnowledgeDomain` — the closed list of
stacks this installation is optimized for:

`software-engineering` (cross-cutting practice) · `web` · `android` ·
`flutter` · `python` · `fastapi` · `ai-integration` · `production`
(deploy, observability, SRE).

Domains make retrieval stack-aware: a Flutter task ranks `flutter`-domain
chunks above `fastapi` ones even at comparable text similarity, because the
query carries the domains in play (derived from the step and project).

## The pipeline

```
files under knowledge roots
  → Document   (parsed; id = relative path; domain; authority; content hash)
  → Chunk      (token-bounded retrieval units, ~knowledge.chunk_target_tokens,
                split on structure with heading_path preserved)
  → index      (searchable; emits knowledge.document.indexed)
```

- **Incremental re-indexing:** the `content_hash` (SHA-256) means an
  unchanged file is never re-chunked; a changed file replaces its chunks
  atomically.
- **Structure-aware chunking:** chunks split on headings/sections, never
  mid-thought, and carry their `heading_path` (e.g. `("Deployment", "Health
  checks")`) so a retrieved fragment stays interpretable out of context.
- **Authority:** each document carries an `authority` weight (internal
  standards ≈ 0.9, imported third-party material ≈ 0.5). Final ranking is
  relevance × authority — *your* conventions outrank a blog post that merely
  matches better.

## Reading: knowledge is a context source

Like memory, knowledge is never queried ad hoc. The index implements
`ContextSource`; retrieval happens inside context assembly — ranked,
token-budgeted, hook-governed — and every included chunk carries provenance
(`doc_id#ordinal`), so a model claim sourced from knowledge is traceable to
the exact section of the exact document.

## The index contract

`KnowledgeIndex` (protocol): `index_document`, `remove_document`, `search`
(returns `ScoredChunk`s), `stats` (per-domain counts, for metrics). The
Phase 3 reference implementation is keyword/BM25 over SQLite FTS; embedding
search is a drop-in replacement behind the same protocol — retrieval quality
is the index's concern, the contract only promises ranked results.

## Curation rules

1. **Provenance in, provenance out.** Material of unknown origin does not
   enter the knowledge tree; every document is attributable to a source and
   a curator (via git history).
2. **Knowledge is versioned like code** — the roots live in the repository,
   changes are diffs, and a wrong document is fixed by a commit.
3. **Prefer fewer, better documents.** Retrieval quality degrades with
   noise; the review question for adding a document is "will a step be
   *wrong* without this?"
4. **Third-party material carries its license.** Anything imported must be
   redistributable in a private repository; when in doubt, link and
   summarize rather than copy.

## Interactions

Context (retrieval path) · skills (a skill's instructions may cite knowledge
documents by id; the citation pulls the current version into context) ·
metrics (`stats` feeds per-domain coverage gauges) · events
(`knowledge.document.indexed`).

## Phase roadmap

Phase 1: domains, document/chunk/query contracts, index protocol, curation
rules — plus the first curated content: the `knowledge/` tree now holds the
engineering DNA and standards library (`knowledge/README.md` documents its
layout, the YAML frontmatter convention the indexer parses, and the
authority levels: 1.0 for `dna/`, 0.9 for `standards/`). Phase 3: the FTS
index implementation that makes this tree retrievable, expansion of the
curated set across the eight domains, staleness reporting (documents
untouched while their domain's gate failures rise).
