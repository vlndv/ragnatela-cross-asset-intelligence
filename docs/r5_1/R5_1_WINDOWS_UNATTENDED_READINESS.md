# R5.1 Windows Unattended Readiness

The explicit Credential Manager source is compatible with a future dedicated Windows user because
the collector reads only one target in that user's vault. Non-secret selector/target metadata may be
provided by that identity's controlled environment; the secret stays outside XML, arguments, Git,
SQLite and logs.

Still required and not authorized here: create the non-admin identity; ACL installed package and
dedicated state/log/backup roots; provision its credential; review/register the existing
least-privilege Task Scheduler XML; define backup retention and alert ownership; and test logout,
reboot, Windows Update, sleep, clock, disk, network loss, token rotation/revocation and graceful
stop.

`WINDOWS_UNATTENDED_STARTUP_NOT_AUTHORIZED`. No task, account, permission or power setting changed.
