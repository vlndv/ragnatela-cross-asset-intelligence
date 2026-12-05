# R6 Intelligence API Endurance Validation

Classification: `READ_ONLY_INTELLIGENCE_API_PASS` for engineering/smoke; 24-hour endurance pending.

The smoke API bound to loopback on an ephemeral port, used a dedicated random bearer token held only
in memory, and exposed no control or execution route. Three concurrent probe sets covered nine GET
routes plus unauthenticated and POST denials: 33/33 expected results, protected authenticated GETs
200, missing token 401 and POST 405. Median latency was 15.0349 ms, P95 25.8295 ms, maximum 27.1388
ms; 33 samples do not support P99. Response sizes remained bounded and database readers did not
contend with the writer. A fresh crash fixture added 20 successful concurrent reads.

This is not a claim of 24-hour API stability.
