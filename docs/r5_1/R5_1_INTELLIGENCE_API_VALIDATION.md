# R5.1 Intelligence API Validation

`READ_ONLY_INTELLIGENCE_API_PASS`.

The API bound only to `127.0.0.1`, used an ephemeral token separate from the OANDA credential and
served concurrently with collection and both recovery events. Forty-eight scheduled probe sets
covered health, latest intelligence, Market Memory, relationships, graph, events, research
evidence, sources and assets, plus a POST rejection: 480 expected results and zero failures.

Latency was 16.0011 ms median, 33.1523 ms nearest-rank P95 and 44.5321 ms maximum. Every protected
GET required authentication; every scheduled POST returned 405. No write or broker route exists.
