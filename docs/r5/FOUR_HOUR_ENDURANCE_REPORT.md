# Four-Hour Endurance Report

Frozen test `R5-20261204-FOUR-HOUR-01` was not started because the required approved OANDA practice
credential and adapter configuration were absent. It is classified `FOUR_HOUR_TEST_NOT_COMPLETED`.

Separately identified segment `R5-20261204-PARTIAL-FED-01` ran from
`2026-12-04T11:54:53.079421Z` to `2026-12-04T11:57:53.084148Z` for exactly 180.000 monotonic
seconds. Three collector cycles occurred. Two provider requests succeeded; 4,457 bytes were
received for USD 0. The run accepted 54 authentic delayed official observations and one derived
spread, inserted no duplicates, recorded no failure/gap/backlog, and stopped through the complete
four-state lifecycle. The full four hours were not completed, collector healthy sampled duration
was 165 seconds across 12 samples (all healthy), and OANDA absence is not a market closure.

Sampled working-set memory median/P95/max was 37,629,952 / 37,670,912 / 37,670,912 bytes. Final stop
reported 37,801,984 bytes. Process CPU at stop was 0.500 seconds. The closed SQLite file grew from
zero to 282,624 bytes; active WAL maximum was 1,339,032 bytes. Queue maximum was zero.

Classification: `FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL`; no four-hour or 24/7 qualification.
