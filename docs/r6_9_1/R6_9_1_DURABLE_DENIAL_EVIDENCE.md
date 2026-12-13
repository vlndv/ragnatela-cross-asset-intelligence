# Durable denial evidence

Four independent ordinary Windows workers published synthetic denials concurrently in the actual dedicated audit directory. All four canonical records survived reopening and checksum validation. A fifth worker exited with code 88 after syncing the temporary file and before publication. The resulting temporary file was checked and only that fixture file was removed. There was no published decision for the interrupted attempt.

Publication uses a same-directory temporary file, file synchronization and a no-replace move with write-through on Windows. Each record carries a canonical payload checksum. A deterministic ordered inventory with an independently retained chain digest detected omitted, reordered, duplicated, truncated and rewritten evidence in tests, including a rewrite with a recomputed per-record checksum. The inventory seals a review batch. It does not make the live directory an automatically anchored append-only log. The directory relies on the owner, SYSTEM and administrative trust boundary for retention.

Records include only allowlisted process reason codes, operating-system time and PID identities, image hashes, phases and decision fields. Raw command lines, credential values and provider authentication headers were excluded. An unavailable or changed audit directory fails admission. Device-level power-loss durability was not measured.
