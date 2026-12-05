# R6 Task Scheduler Readiness

Classification: `TASK_SCHEDULER_INSTALLATION_NOT_AUTHORIZED`.

The generator now emits a disabled, demand-start R6 qualification definition with no boot/logon
trigger, least-privilege dedicated SID, explicit executable and working directory, absolute state,
evidence and receipt paths, no secret argument, `IgnoreNew` single-instance policy, three restarts at
two-minute intervals, 25-hour execution cap, no wake-to-run, and no hard termination. LocalSystem and
built-in service identities are rejected.

Generate for review with `ragnatela r6-task-spec ...`; redirect only into an owner-approved private
path. Inspect the XML and resolved executable identity. Do not register it yet. Later registration,
credential prompt, enabling, manual start, and uninstall/rollback require separate owner approval.
R6 did not invoke Task Scheduler APIs or enable automatic startup.
