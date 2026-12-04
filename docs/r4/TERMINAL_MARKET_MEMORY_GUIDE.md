# Terminal Market Memory Guide

Run `ragnatela dashboard` against a private `RAGNATELA_STATE_ROOT`. The existing ASSETS screen now includes a bounded Market Memory history with revision metadata, availability classification, source/receipt/first-available timestamps and explicit stale/unavailable state.

The UI is read-only and does not acquire the collector lease. Closing it does not stop the collector. Exact historical inspection remains available through `ragnatela inspect` and `ragnatela replay`.
