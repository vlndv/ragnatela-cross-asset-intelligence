# Intelligence Snapshot Continuity

Snapshot construction remained deterministic for identical valid/known-at cutoffs. Protected R4
state was unchanged. The official-source R5 snapshot fingerprint was
`05e733613849cdf9d4ce9ff0afcbc128c0b3e3a862a23d95efca3f61ef82e9a4` and matched after isolated
restore. The synthetic pre/post-restore fingerprint also matched. Late information did not appear
at the pre-window known-at cutoff.
