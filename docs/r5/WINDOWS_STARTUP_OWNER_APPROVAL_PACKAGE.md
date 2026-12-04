# Windows Startup Owner Approval Package

No approval is implied. Before automatic startup, the owner must explicitly approve:

1. Dedicated user identity and reviewed ACL inventory.
2. Exact executable hash, state/log/backup roots, and provider secret storage.
3. The generated XML, boot trigger, `IgnoreNew` behavior, and bounded restart count.
4. Clock, disk retention, Windows Update/reboot, logout, network and credential-expiry procedures.
5. Local alert ownership and incident response.
6. A supervised registration/reboot test and rollback procedure.
7. Whether a separate 24-hour soak has passed its frozen matrix.

Only after that approval may an administrator register the reviewed task. R5 did not register it,
change power settings, create an account, or authorize unattended operation.
