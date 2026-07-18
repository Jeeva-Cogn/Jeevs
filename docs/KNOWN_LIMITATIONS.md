# Known Limitations

Jeevs is honest about what it does not do. These are documented, not hidden.

1. Prime's public API has no mid-run resume: a directive executing when the process dies is reported as unfinished, not silently resumed.
2. Cross-process claim atomicity relies on a transactional backend; the in-process asyncio lock guarantees single-node correctness only.
3. The security dependency check is an inventory, not a CVE scan — this environment has no offline vulnerability database.
4. Deployment manifests are production-ready files but require a real container runtime or cluster to apply; they are not simulated.
5. Benchmark absolute latencies are machine-dependent; only the methodology and relative shape are reproducible across machines.
6. Model-backed generation requires ANTHROPIC_API_KEY; without it, reads and planning work but generation is unavailable.
