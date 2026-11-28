---
name: aidlc-optimize
description: Improve code performance or resource use against an observed bottleneck or explicit target. Use for latency, throughput, memory, cost, or scalability work that needs measurement.
---

# Optimize code

Define the user-visible target and measure a reproducible baseline before changing code when the environment permits. Profile or inspect the specific hot path; distinguish data volume, I/O, algorithmic work, allocation, and network effects. Choose the smallest change likely to move the target. Avoid speculative caching, concurrency, new dependencies, or architecture changes without evidence they help.

Benchmark under comparable inputs after the change and run correctness and regression checks. Report the baseline, result, measurement method, and tradeoffs. If measurement is unavailable, label the change as a hypothesis and give a concrete verification plan; do not claim a speedup. Pair with `aidlc-simplify` when optimization introduces unnecessary complexity.
