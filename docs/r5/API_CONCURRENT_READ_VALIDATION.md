# API Concurrent Read Validation

Status: `READ_ONLY_INTELLIGENCE_API_PASS`.

During the recovered synthetic writer, 20/20 authenticated loopback intelligence reads passed:
minimum 4.881 ms, median 6.751 ms, maximum 8.977 ms. Against the stopped official-source database,
20/20 reads passed with minimum 6.953 ms, mean 12.222 ms, and maximum 32.320 ms. Regression tests
cover health, current/historical intelligence, Market Memory, graph, event, outcome and evidence
routes; non-GET is 405 and no write/order route exists.
