# Windows Operational Readiness

The existing Task Scheduler XML generator remains preparation-only. It requires a non-LocalSystem SID, uses the explicit executable and state directory, applies single-instance `IgnoreNew` behavior and restart policy, and does not write an XML file or register a task.

Operator prerequisites: dedicated least-privilege account; read/write access only to private state/log directories; read access to a protected secret source; synchronized system clock; disabled credential logging; backup directory capacity; tested emergency stop via `ragnatela observatory-stop`. Windows sleep, shutdown and network loss remain observable gaps.

No task was installed, no power settings changed, and no VPS was provisioned. Separate owner approval is required.
