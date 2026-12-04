# R5.1 Remaining Operational Gates

Completed in R5.1: secure practice credential qualification, both metal entitlements, independent
five-source 14,400-second endurance, adapter timeout recovery, forced crash/stale-lease recovery,
cursor continuity, duplicate prevention, concurrent API/terminal reads, and online/final
backup/restore.

Still required for genuine 24/7 qualification:

1. Separate owner authorization for a supervised 24-hour soak.
2. Creation and ACL qualification of a dedicated non-administrator Windows identity.
3. Owner-approved Task Scheduler registration using the reviewed secret-free specification.
4. Actual logout, reboot, Windows Update, sleep/hibernation, longer network outage, disk-pressure,
   credential rotation/revocation, backup retention and alert-ownership tests.
5. Operational review of the conservative persistent `DEGRADED` state after a resolved historical
   collection failure.

`TWENTY_FOUR_HOUR_SOAK_NOT_EXECUTED`; `WINDOWS_UNATTENDED_STARTUP_NOT_AUTHORIZED`;
`NOT_24_7_SOAK_QUALIFIED`.
