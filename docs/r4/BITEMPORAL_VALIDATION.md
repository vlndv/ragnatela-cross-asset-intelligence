# Bitemporal Validation

Tests create a market fact at 10:00, expose it at 10:00, and append a provider correction at 10:10. A 10:05 information cutoff returns only the original value; a 10:10 cutoff returns the correction; `ALL` returns both versions. A separate API test stores a 10:00 fact first available at 10:10 and proves a 10:05 query returns `NO_MATCHING_OBSERVATIONS`.

Graph and relationship queries independently enforce valid time and record/availability time. Snapshot construction rejects a `known_at` earlier than `valid_as_of`. No forward fill is performed.
