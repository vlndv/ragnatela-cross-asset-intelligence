# RAGNATELA Terminal Dashboard Guide

Install the optional dashboard dependencies and launch:

```powershell
python -m pip install ".[dashboard]"
ragnatela dashboard
```

The dashboard is read-only and does not own the collector. Closing it leaves `ragnatela observatory-run` unaffected.

Keys `1`–`8` select:

1. OVERVIEW
2. ASSETS
3. CORRELATIONS
4. DIVERGENCES
5. REGIMES
6. RELATIONSHIP GRAPH
7. RESEARCH
8. SOURCES & HEALTH

Left/right change screens, `r` refreshes, and `q` closes the dashboard. The graph uses recorded edges only and a stable gold-centered evidence list.

Other implemented commands:

```powershell
ragnatela inspect XAUUSD --as-of 2026-12-01T12:00:00Z
ragnatela correlations --as-of 2026-12-01T12:00:00Z
ragnatela divergences --as-of 2026-12-01T12:00:00Z
ragnatela regimes --as-of 2026-12-01T12:00:00Z
ragnatela graph --at 2026-12-01T12:00:00Z
ragnatela replay --start 2026-12-01T09:00:00Z --end 2026-12-01T12:00:00Z
ragnatela provider-health
ragnatela backup --destination D:\backups\ragnatela.sqlite3
ragnatela observatory-stop
```

Unimplemented functionality is not represented as an operational command. In particular, there are no order, broker, portfolio or model-inference commands.
