# R6.4 Future Live Qualification Protocol

Proposal only. Not authorized and not executed.

## Required owner receipt

The receipt must bind:

- a fresh run ID;
- candidate `00f62c9ce39752210e3697eebc78527ffc8300b8` and exact protocol version;
- `PER_REQUEST` and `PERSISTENT_EXPERIMENTAL` comparison arms;
- the OANDA practice host and only XAUUSD/XAGUSD completed M5 candle paths;
- Windows Credential Manager source without exposing the token;
- fresh state and private-evidence roots;
- maximum duration and absolute GET/request budget;
- USD 0 ceiling and no trading/account mutation authority;
- stop, recovery, ownership and isolated scheduling rules;
- explicit approval identity and UTC timestamp.

## Measurements

Record attempts, collection-cycle success, 504 and transport failure counts, connection generations, new connections, latency distribution, stale-socket failures, coverage, freshness, gaps, recovery latency, duplicates, cursor state, memory, handles/sockets and WAL/database growth. Preserve both arms independently; do not blend data or erase failure history.

## Decision rule

No reliability claim should be accepted from a short or single-session run. The protocol must predeclare duration, sample size and acceptance thresholds. Any future activation or merge remains a separate owner decision after evidence review.

`LIVE_OANDA_QUALIFICATION_NOT_AUTHORIZED`

`LIVE_OANDA_QUALIFICATION_NOT_EXECUTED`
