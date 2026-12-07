# R6.5 Experimental Design

## Arms

- A: `PER_REQUEST` control.
- B: `PERSISTENT_EXPERIMENTAL` experimental.

Both use OANDA practice, XAU_USD and XAG_USD only, `M5`, count 48, `price=MBA`, `smooth=false`, complete candles only, identical UTC and persistence rules.

## Crossover

Thirty sequential blocks alternate order:

- odd block: A then B;
- even block: B then A.

The design balances first/second position 15 times per arm and narrows, but cannot eliminate, time/provider-load confounding. Arms never issue requests concurrently. No missed block is replayed concurrently or appended beyond the deadline.

## State

Each arm uses distinct fresh research state under one fresh run identity and a private evidence root outside Git. One coordinator serializes execution. R6.2 roots, leases and evidence are forbidden.

## Mechanical versus reliability conclusions

Mechanical qualification asks whether both policies can execute correct requests, preserve data/state and produce comparable diagnostics within budget. Reliability asks whether failure rates differ. Thirty minutes and at most 480 attempts cannot normally establish a rare-event 504 effect; no-event results are explicitly inconclusive.
