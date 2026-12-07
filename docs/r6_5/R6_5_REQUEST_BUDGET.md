# R6.5 Request Budget

## Calculation

| Term | Value |
|---|---:|
| Blocks | 30 |
| Arms per block | 2 |
| Instruments per arm | 2 |
| Scheduled GETs without retries | 120 |
| Maximum collection attempts | 4 |
| Absolute GET ceiling | 480 |

The ceiling is `30 × 2 × 2 × 4 = 480`. This safely covers the worst case where both instrument GETs occur on every application attempt. Actual failure on the first instrument may consume fewer requests, but unused budget is never repurposed beyond 480.

The guard increments immediately before delegation. The 481st request raises `RequestBudgetExceeded` before network transmission. It records policy, path, instrument and collector attempt. Reconnection without a GET does not consume GET budget; any later collector-authorized GET does.

The proposed rate is far below OANDA's published guidance of limiting established-connection requests to 100/s and new connections to 2/s. [OANDA best practices](https://developer.oanda.com/rest-live-v20/best-practices/). The budget is independent of R6.2 and fixed in the pending owner receipt.
