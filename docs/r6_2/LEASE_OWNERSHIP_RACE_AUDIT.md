# Lease Ownership Race Audit

V1 exclusive creation was atomic only for a missing file. Renewal and release used token checks followed by separate filesystem replacement/unlink operations. Stale takeover used a separate read/age decision and rename/create sequence. A contender could change the file between a former owner's token check and replacement, and the database had no ownership generation to reject the former writer.

V2 serializes ownership transitions with SQLite `BEGIN IMMEDIATE`. Contenders cannot both advance the singleton generation. Renewal and release compare owner ID, secret token and generation in that transaction. Persistent mutations perform the same comparison in their own writer transaction. The JSON mirror is non-authoritative and cleanup compares owner ID and generation while the database writer lock prevents a successor transition.

Independent Windows `spawn` processes produced exactly one generation-1 winner and one `ActiveOwnershipError` loser. A live owner also remained exclusive after 121.609151 actual seconds; the contender was rejected and the owner completed a fenced post-boundary cursor write.
