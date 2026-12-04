# Graph Historical Replay Validation

`graph_snapshot(valid_at, known_at)` applies two independent predicates: `valid_from <= valid_at` and `recorded_at <= known_at`. Historical playback passes its playback end as valid time and its information cutoff as known time.

R4 tests retain previous versions and reject future snapshot cutoffs. The terminal graph screen calls the same read-only reconstruction path and labels it `VALID_TIME_AND_INFORMATION_CUTOFF`.
