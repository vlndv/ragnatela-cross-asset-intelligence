# Provider Data Semantics Comparison

| Dimension | OANDA practice | Twelve Data |
|---|---|---|
| XAUUSD M5 | Authentically qualified as XAU_USD | XAU/USD listed; 5min generally documented; paid/live access unverified |
| XAGUSD M5 | Authentically qualified as XAG_USD | XAG/USD listed; 5min generally documented; paid/live access unverified |
| Completion | Explicit candle `complete` flag | Bar-open timestamps and delayed publication documented; no explicit complete flag found |
| Price basis | Mid OHLC plus bid/ask close (`price=MBA`) | Aggregate OHLC; bid/ask M5 not documented |
| Historical coverage | Latest bounded count in current adapter | Intraday generally months/years; exact symbols require entitled query |
| Timestamp | UTC; candle interval start | `timezone=UTC` available; datetime is interval start |
| Volume | Provider price-count/tick-like volume, not centralized volume | Optional by instrument type; metal meaning unverified |
| Reliability | R6.2 observed 504s and two exhausted cycles | No empirical RAGNATELA evidence |
| Zero-cost sustainability | Existing practice entitlement; zero recorded expenditure | Commodity market data excluded from Basic; 2,880 credits/day would exceed Basic cap anyway |
| Persistence/licensing | Existing private research use only; no redistribution claim | Internal storage tier-dependent; redistribution separately licensed; deletion on termination |
| Integration | Existing adapter and provenance | New symbol, completion, entitlement, rate and license controls needed |

Both feeds describe bar-open timestamps, but this does not make prices interchangeable. OANDA is a broker-derived practice feed with explicit mid/bid/ask components. Twelve Data labels the metals as Commodity Aggregate and documents OHLC. Different liquidity, aggregation, session and late-data rules can produce legitimate differences.

Any future side-by-side collection must store distinct provider IDs, observation identities and reliability metrics. Cross-provider disagreement is a research measurement, not an automatic correction or substitution signal.
