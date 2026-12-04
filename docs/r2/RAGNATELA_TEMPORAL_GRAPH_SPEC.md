# RAGNATELA Temporal Graph Specification

The initial graph is relational; no graph server is required.

Nodes support instruments, sources, observed regimes, divergence events, hypotheses and studies. Edges support `CORRELATED_WITH`, `DIVERGED_FROM`, `OUTPERFORMED`, `CHANGED_REGIME`, `OBSERVED_BY` and `TESTED_IN`.

Every analytical edge stores separate `valid_from` and `recorded_at` timestamps and references the immutable relationship calculation that supports it. Snapshot queries require both a valid-time and knowledge-time cutoff. New states append new edges; earlier states are never overwritten.

Correlation edges describe measured return relationships. They are not causal evidence. The terminal graph uses a stable XAUUSD-centered presentation, explicit edge labels, quality/staleness markers and recorded values. It does not animate or reposition nodes randomly.
