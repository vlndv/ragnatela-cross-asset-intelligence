# Backup and Restore Validation

Status: `BACKUP_RESTORE_PASS`.

The protected R4 supported backup checksum was
`2f832a2ba3d6881693bc123ac82fdc52924bb51ef56aa8770c9110c4e2ac0efb` and restored all 254 records.
The stopped official-source R5 state produced a 282,624-byte backup with SHA-256
`5c1295e6d42a542d71022353d1312b5f321beefd65b43ce1731733cdfd75212e`; restore integrity was `ok`
and all 55 observations, two relationships, two edges, two cursor positions, and the snapshot
fingerprint were preserved. The synthetic crash state also restored its observation, cursor, and
snapshot fingerprint.
