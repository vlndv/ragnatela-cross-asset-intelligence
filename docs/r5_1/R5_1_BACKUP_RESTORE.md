# R5.1 Backup and Restore

`BACKUP_RESTORE_PASS`.

The minute-180 online backup was 2,600,960 bytes with SHA-256
`9be4a7d33de2e7dd82d49826631f73125a8d68d223839c75819fd172fd234dcb`.
The final stopped-state backup was 3,026,944 bytes with SHA-256
`9186cef9006ca9588323e928255a3fdb12d8096abca138b7ffe1980fe7bf8f4a`.

Both restored into unused isolated destinations. Each restore returned SQLite `ok` and reproduced
its backup's observation/relationship/graph/event/request counts, cursor manifest and deterministic
intelligence snapshot. The source state was never overwritten.
