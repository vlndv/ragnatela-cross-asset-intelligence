# R4 Preservation Report

- R3 parent commit/tree verified before branching.
- Remote production main was not checked out, modified or merged.
- Original certified R3-R10 numerical modules were not edited.
- R3 private SQLite was copied byte-for-byte before migration; source and copy hashes matched.
- Schema migration is additive and preserved all 156 original observation rows.
- Original Pleroma and PLEROMA-XAU were used only for read-only identity/credential lookup; no protected file was written.
- No broker account-state endpoint, order route, paid inference, paid data purchase, startup installation or cloud deployment occurred.

Final protected-system fingerprints and Git identities are recorded in `FINAL_ENGINEERING_VALIDATION.md` after read-only verification.
