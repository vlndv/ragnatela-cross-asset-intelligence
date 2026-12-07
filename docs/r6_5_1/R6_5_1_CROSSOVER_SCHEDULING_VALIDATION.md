# Crossover Scheduling Validation

The V2 schedule contains 30 one-minute blocks and 60 sequential arms. Odd blocks are `PER_REQUEST` then `PERSISTENT_EXPERIMENTAL`; even blocks reverse that order. Each arm requests XAU_USD and XAG_USD with the exact frozen M5/MBA/count-48/smooth-false query.

The offline end-to-end test observed 120 GETs and both policies in the required first four-arm order. Missed blocks are recorded as `MISSED_NO_CATCH_UP`. The deadline is bound once; recovery derives remaining time from the original UTC deadline.

