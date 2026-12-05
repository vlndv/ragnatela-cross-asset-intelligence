# R6 Publication Security Audit

The R6 module has zero Bandit findings. Repo-wide Bandit found zero high, ten medium and twelve low
findings: medium items are fixed-table/fixed-clause SQL with bound values; low items are assertions,
the existing shell-free fixed-argument supervisor, and in-memory token clearing. The new R6 assert,
dynamic count queries and token-clearing false positive were removed. Dependency audit reported no
known vulnerabilities. Ruff passed the changed R6 code; the legacy R2 test was checked with its
pre-existing style rules excluded.

Source scans found no production OANDA host, broker order/position/trade routes, order submission,
Task Scheduler registration, service creation, hardcoded bearer value or R6 secret reference.
Private state, databases, restores, authorization receipts and runtime timelines are excluded under
`evidence/r6/`. Public evidence contains counts/timestamps only, not raw OANDA price data or tokens.

Wheel and sdist built successfully. Metadata is name `ragnatela-cross-asset-intelligence`, version
`1.4.1.dev0`, Python `>=3.11`, `License-Expression: Apache-2.0`; both artifacts include `LICENSE`.
Wheel SHA-256: `681eb75fa5fbcdd75210054a404e99a7ec998684d53f40dbfebe930804be2378`.
Sdist SHA-256: `e410746a9c2cd8b33a9c9e553e15306790c05a12a24a63ef2103cee9d1a6ba8c`.

No release tag or package upload is authorized or performed.
