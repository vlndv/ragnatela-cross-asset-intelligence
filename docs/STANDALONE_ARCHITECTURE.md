# Standalone architecture

The dependency direction is:

```text
supplied observations -> contracts/alignment -> features -> association
  -> relationship -> transmission -> neutral regime -> immutable handoff/replay
```

`canonical` and `state` are package-owned foundation contracts. `providers` is a
protocol only. `board` and `local_data` are bounded adapters for supplied facts and
authorized external files. `intelligence` is a versioned immutable envelope that
keeps raw observations, derived indicators, classifications and hypotheses in
separate fields. `api`, `health`, `config` and `cli` expose read-only offline-safe
operations.

RAGNATELA has no broker, order, position, sizing, strategy registry, macro-news,
model-inference or final-entry authority. Consumers may use the R9 handoff or the
standalone snapshot only as optional context. An unavailable service or missing
input remains `UNKNOWN`/`UNAVAILABLE`; there is no synthetic neutral fallback.
Service lifecycle and access events use JSON logging with recursive sensitive-field
redaction; request targets and query strings are intentionally not logged.

Operational defaults are loopback-only, live collection disabled, no credentials,
no background scheduler and no persistent mutable database. Provider retries and
circuit breakers are not active because no live provider is implemented. A future
live adapter must add bounded retry/rate-limit/circuit contracts without changing
the frozen analytical semantics.
