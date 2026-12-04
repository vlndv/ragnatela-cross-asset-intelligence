# Historical Query Validation

Bounded tests cover source/timeframe/price-basis filtering, page cursors, a 500-row maximum, malformed timestamps and unknown cursors. SQL values are parameterized; an injection-shaped instrument string is treated as a literal and returns no observations.

The R3 historical playback path remains operational. R4 snapshot tests prove stable fingerprints for identical stored state and cutoffs even when `generated_at` changes. Unavailable history is explicit and never synthesized.
