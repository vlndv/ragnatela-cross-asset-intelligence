# R6.5 Future Live Execution Plan

This plan is not executable authorization.

1. Owner reviews candidate, protocol, budget, roots and stop conditions and separately supplies an offset-aware `AUTHORIZED` receipt.
2. Checkout the exact candidate in a clean isolated worktree; verify commit/tree and protocol fingerprint.
3. Confirm Windows Time synchronized with absolute offset ≤2 seconds.
4. Confirm proposed roots are absent/empty and not R6.2 paths; verify no conflicting collector, lease or listener.
5. Only now retrieve `RAGNATELA/OANDA/PRACTICE` from Windows Credential Manager in memory and validate presence/source without logging it.
6. Acquire independent fenced state, bind immutable UTC start/deadline, initialize budget 480 and private evidence.
7. Execute the frozen 30-block schedule sequentially. Before every GET, verify parameters and consume budget. Never catch up by overlap.
8. On interruption, preserve checkpoint, budget, failures and gaps. Resume only within the same deadline and authorization; never repeat completed blocks.
9. Stop at deadline or any safety condition, close both transports, persist final state, release leases and validate SQLite/evidence.
10. Analyze by frozen denominators and incident clusters. Do not merge or activate based solely on connection reduction.

Separate owner decisions are required for any live launch, extension, altered budget/protocol, production activation or merge.
