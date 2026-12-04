# Temporal Graph Live Validation

The supervised database contains eight relationship records and eight graph edges: two correlation and two relative-strength versions for XAUUSD/XAGUSD, plus one correlation and one relative-strength record for US10Y/US02Y at the initial checkpoint, followed by a later metal relationship version.

Each edge references the exact relationship record, sample count, window, algorithm version, value, quality and `causal_claim: false`. New 01:25Z and 01:30Z metal states appended new edges; prior 01:20Z edges remained queryable. No edge is manufactured for an unavailable pair.

Historical playback proved bitemporal behavior: an edge is selected only when both its valid time and record/availability time satisfy the requested cutoffs.
