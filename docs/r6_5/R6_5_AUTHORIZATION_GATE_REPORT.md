# R6.5 Authorization Gate Report

## Decisions

- R6.2 final classification: **`R6_24H_ENDURANCE_PARTIAL`**.
- R6.5 readiness classification: **`R6_5_READY_FOR_LIVE_OWNER_AUTHORIZATION`**.
- Live status: **`R6_5_LIVE_AB_NOT_AUTHORIZED`**.
- Execution status: **`R6_5_LIVE_AB_NOT_EXECUTED`**.
- Production status: **`PERSISTENT_TRANSPORT_NOT_PRODUCTION_ACTIVATED`**.

## Why R6.2 is PARTIAL

The stable final ledger records all frozen gates true except `no_unexpected_provider_failures=false`. Two OANDA collection cycles exhausted all four attempts and remained `FAILED` with `READONLYTRANSPORTERROR`, despite later gap closure. The final database records 56 HTTP 504 attempts: 48 transient failures recovered within 33 successful collection cycles, and eight failures in the two exhausted cycles. Retry and circuit behavior complied with policy; the exhausted collections nevertheless violate the original acceptance criterion.

R6.2 otherwise completed 86,400 monotonic seconds, stopped cleanly, persisted `STOPPED`, released generation ownership, closed every gap, passed SQLite and all four backup/restore checks, preserved Market Memory/graph state, achieved full source coverage, passed all 3,168 API outcomes and 288 terminal probes, and stayed within every resource ceiling. The final `REPEATED_PROVIDER_FAILURE` warning is `RESOLVED`, not erased; the gate remains failed.

## Why R6.5 is ready for an owner decision

The executable candidate/tree and frozen protocol fingerprint match exactly. The preparation branch and all 24 manifest hashes match. The proposed state and evidence roots remain absent, root identities recompute exactly, Windows Time is synchronized within two seconds, and no conflicting collector remains after R6.2 exit. Offline tests passed on Python 3.11 and 3.14: 362+1 full, 78+1 focused and 74/74 numerical on each runtime.

No live provider request or credential lookup occurred. The current receipt is intentionally non-executable: `PENDING_OWNER_DECISION` with null approval. An identical private pending copy was prepared outside Git under the proposed run's `private-authorization` sibling directory; the state and private-evidence roots remain absent. Credential validation is a post-authorization launch gate, not evidence gathered during preparation.

## Unresolved items

There is no R6.5 engineering-candidate blocker. The following authority/runtime gates remain:

1. The owner must separately issue the exact authorization in `R6_5_LIVE_AB_OWNER_DECISION_REQUIRED.md` with a real offset-aware UTC timestamp.
2. A private receipt must match that statement exactly and pass the executable validator.
3. Immediately before launch, the harness must recheck synchronized clock, fresh bound roots, no conflicting collector, exact candidate/protocol and request ceiling.
4. Only then may it retrieve and validate the practice token from `WINDOWS_CREDENTIAL_MANAGER:RAGNATELA/OANDA/PRACTICE`.
5. Any failed gate stops before the first GET. No approval may be inferred from this review.

## Authorization boundary

The proposed authorization is limited to one run, `R6-5-LIVE-AB-PROPOSED-001`, for 1,800 seconds and at most 480 transmitted GET attempts to the two frozen read-only candle routes. It grants no trading, production activation, paid access, 24-hour run, automatic failover, public exposure, Task Scheduler/service installation or main merge.

The exact owner text is in `R6_5_LIVE_AB_OWNER_DECISION_REQUIRED.md`. Until the owner supplies it separately, stop at this gate.
