# Network Interruption Test

Status: `NETWORK_RECOVERY_PASS` for isolated adapter-level engineering validation.

`FaultInjectingProvider` failed exactly the first two calls. With reconnect attempts zero and circuit
threshold two, the observed sequence was `FAILED, FAILED, CIRCUIT_OPEN, SUCCESS` after the fixed
reset interval. Existing observations remained intact, no observation was fabricated, retries were
bounded, and successful availability closed both durable outage gaps. This test did not disable
global Windows networking and did not use a live OANDA credential. The frozen live minute-60
injection remains unexecuted because the four-hour run did not start.
