# API Point-in-Time Validation

The API maps `valid_as_of` to market valid time and `known_at` to information availability. Snapshot construction rejects a known-at cutoff earlier than valid-as-of. Market Memory applies `first_available_timestamp <= known_at`, then filters revision versions by correction record time.

Tests prove a 10:00 observation received at 10:10 is absent at a 10:05 cutoff. A corrected value is likewise unavailable before its correction time. Retrospective mode has a separate label and is never returned by the historical endpoint.
