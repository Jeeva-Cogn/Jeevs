# Retrieval Pipeline

## Purpose
Build retrieval-augmented features as a measured ranking system: structure-
aware chunks with provenance, deliberate indexing, and quality that is a
number on a labeled set — tuned against measurements, never anecdotes.

## Scope
In: chunking, embedding/index strategy, hybrid retrieval, reranking policy,
quality measurement, grounding fidelity.
Out: the model call itself (model-integration), what gets *packed* into
context (context-engineering owns assembly policy), corpus curation (the
knowledge system's rules govern what enters).

## Standards
Binding rules: the knowledge system's chunking/provenance design
(`docs/subsystems/knowledge-system.md` — this skill generalizes it to
product features); PERF-1 measurement (`knowledge/standards/
performance-standards.md`); SEC-9 — retrieved stores inherit the data's
classification (`knowledge/standards/security-standards.md`).

## Patterns
- **Chunk on structure, not length alone**: split at headings/sections/
  code-block boundaries toward a target token size; never mid-thought.
  Each chunk carries `doc_id`, `ordinal`, `heading_path`, and content hash —
  provenance is non-negotiable; an uncited retrieval result is a rumor.
- **Label before you tune**: 30–100 real queries with graded relevant
  chunks. Metrics: recall@k (does the answer's evidence make the cut?) and
  MRR/nDCG for ordering. The labeled set is versioned; every pipeline
  change reports the delta (the eval-set discipline, retrieval edition).
- **Hybrid as the default posture**: lexical (Postgres FTS/BM25-class) +
  vector similarity, fused (e.g. reciprocal rank fusion) — lexical catches
  identifiers and exact terms embeddings blur; vectors catch paraphrase.
  Postgres+pgvector is the house starting point (one store, one backup
  story) until measurements demand more.
- **Retrieve wide, rerank narrow, pack tight**: candidate k of 20–50, rerank
  (cross-encoder or model-scored) to the handful that fits the context
  budget; the packing itself follows context-engineering's tier rules.
- **Grounding contract**: generated answers cite chunk provenance; the
  feature surfaces citations so unverifiable claims are visible (Article I
  applied to RAG output).
- **Index lifecycle**: re-embed only changed chunks (content hash);
  embedding-model changes re-index behind a version tag with A/B
  measurement before cutover (MIG-3 thinking for indexes).

## Anti-patterns
- Fixed-size character chunking through code and tables — destroys the
  units of meaning retrieval needs.
- Tuning k/thresholds by eyeballing one query — the labeled set exists so
  this is measurable.
- Vector-only pipelines failing on exact identifiers (error codes, names).
- Stuffing top-k wholesale into context — retrieval ends where
  context-engineering begins; irrelevant context is worse than absent.
- Mixed-classification corpora in one index without access filtering —
  retrieval becomes an authorization bypass (SEC-8 applies to chunks).

## Templates
Quality report per change:
```
pipeline: support-kb v7 -> v8 (chunking: structure-aware, target 500 tokens)
labeled set: v3 (64 queries)
             recall@8   nDCG@8
v7 (chars)     0.61      0.55
v8 (struct)    0.83      0.74     [runs + per-query diffs attached]
latency: p95 retrieve+rerank 210ms (budget 300ms)
regressions: 2 queries (identifier-heavy) — fixed by hybrid fusion weight 0.4
```

## Checklist
- [ ] Chunks structure-aware with full provenance + hash
- [ ] Labeled query set exists, versioned; deltas reported per change
- [ ] Hybrid retrieval unless measurement justifies single-mode
- [ ] Rerank stage bounded by the context budget downstream
- [ ] Access classification enforced at query time
- [ ] Incremental re-index by hash; embedding upgrades versioned + measured

## Validation
TEST_REPORT/FILE evidence: the metric run on the labeled set with deltas;
latency percentiles against the stated budget; a provenance test proving
every returned chunk resolves to its source section.

## Review
Judgment checks: read the worst five queries' results — is the failure
chunking, recall, or ranking (each routes differently)? Does any chunk
outrank its own document's better section (heading-path weighting)? Is the
labeled set still representative of real traffic?

## Failure modes
- Great metrics, bad answers → the labeled set drifted from real usage;
  refresh from production queries (with consent/classification rules).
- Identifier lookups fail → lexical leg missing or under-weighted.
- Stale index serving deleted docs → deletion must propagate to chunks
  (the forget path, DB-4 hard-delete semantics).
- Latency blowups at corpus growth → index type/params revisit (this is a
  measured capacity event — loop in load-testing, not guesswork).
