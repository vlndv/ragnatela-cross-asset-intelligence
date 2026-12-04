# Cursor and Duplicate Validation

Status: `CURSOR_RECOVERY_PASS` and duplicate prevention PASS in isolated recovery validation.

The crash fixture deliberately returned the same identity after restart. Its cursor digest matched
before, after, and after restore; the observation count stayed one and the replay was counted as one
rejected duplicate. The live official-source segment inserted 54 provider records, had zero
duplicates, then correctly rate-limited later cycles. No timestamp ordering violation or cursor
regression was found.
