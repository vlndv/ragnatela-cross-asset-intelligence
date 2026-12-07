# R6.4 Offline A/B Comparison

Command: `.venv\Scripts\python.exe tools\r6_4_offline_ab.py --requests 10`

The recorded run used identical localhost HTTPS response bodies and request order.

| Measure | `PER_REQUEST` | `PERSISTENT_EXPERIMENTAL` |
|---|---:|---:|
| GET attempts | 10 | 10 |
| Successful responses | 10 | 10 |
| Failed responses | 0 | 0 |
| Accepted TCP/TLS connections | 10 | 1 |
| TLS handshakes inferred from accepts | 10 | 1 |
| Response bytes | 150 | 150 |
| Connection recreations | 0 | 0 |
| Median latency, ms | 5.198350 | 0.872200 |
| Minimum latency, ms | 4.458800 | 0.682200 |
| Maximum/p95 latency, ms | 7.050400 | 5.670200 |
| Tracemalloc peak, bytes | 55,618 | 45,246 |
| Retained connection after close | false | false |

Semantic equivalence was true and external provider requests were zero. Latency and memory values describe one local synthetic run and are not general performance estimates. The robust finding is the counted connection reduction under a cooperative local HTTP/1.1 server.
