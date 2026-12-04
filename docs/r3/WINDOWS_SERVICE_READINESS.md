# Windows Service Readiness

The collector is independent of Textual and runs with `ragnatela observatory-run`. It has an exclusive lease, heartbeat, cursor recovery, bounded retries, circuit breaker, durable gaps and a stop sentinel.

The Task Scheduler XML generator is preparation-only. It now requires an operator-supplied dedicated account SID, rejects LocalSystem (`S-1-5-18`), requests `LeastPrivilege`, uses `IgnoreNew`, specifies bounded restart-on-failure and passes an explicit absolute state root. It never embeds a provider token. No task was registered or enabled.

Example generation (do not install without separate authorization):

```powershell
ragnatela service-spec --platform windows --executable C:\Path\To\ragnatela.exe --principal-id S-1-5-21-... > ragnatela-task.xml
```

The operator must provision provider variables securely for that dedicated identity and review the XML. Windows sleep, shutdown, internet loss and market closure still create observation gaps. Power settings were not changed.
