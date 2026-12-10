# BELIAL Python identity investigation

At 2026-12-10T01:43:58Z, the read-only diagnostic re-observed the BELIAL
redirector PID 12468 and base Python PID 12496 in the same Windows session.
The physical base interpreter was the configured Python 3.14.6 venv home
interpreter. The base process's argv[0] matched the redirector's physical
image rather than its own. The parent was created before its child and the
remaining argument vectors were identical. The structured module was a
BELIAL entry; no RAGNATELA collector command or exact root binding was present.
No unrelated raw argument vector is published.

V4 checked image/argv[0] equality for external records before command
classification. It allowed the redirector alias only for the verified self
chain. Consequently the independently observed BELIAL worker produced
AMBIGUOUS_PROCESS even though the relationship could be explained.

V5 requires actual images, a chronological same-session parent link, matching
complete tails, an absolute venv Scripts interpreter, and a unique readable
adjacent pyvenv.cfg home matching the physical worker image. It parses the
command after that verification. The observed alias satisfies the structural
classifier with the diagnostic data. A same-root collector stays a collector
even if launched through the identical redirector pattern or given another run
ID. An active SQLite owner still blocks.

This is not a name, account, path or repository whitelist. An unavailable field,
contradictory alias, malformed command or unresolved root intent is a blocker.
The structured entry check is static identity evidence, not a claim about all
code an unrelated application might execute in the future. SQLite remains
authoritative. No BELIAL process or file was modified.
