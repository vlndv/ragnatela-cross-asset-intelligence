# Authorization replay protection

| State | Durable behavior |
| --- | --- |
| Unused valid consent | At most three atomically reserved attempt slots per run in the bound audit directory. The same approval retains its original deadline. |
| Rejected attempt | The consumed marker is absent unless the final admission boundary was already reserved. An otherwise valid retry needs a remaining slot and the original still-fresh signed receipt. |
| Pre-credential consumption | An immutable no-replace marker keyed by run ID is published before the credential callback could be allowed. A second process cannot claim the same marker. |
| Crash after consumption, prior to callback | The run stays consumed. A crash does not create another opportunity. |
| Transmitted/complete or interrupted recovery | This offline component has no request or live recovery adapter. It refuses a second first-admission attempt. Historical V7 recovery and its journal remain frozen. A future same-run continuation must separately prove the original anchored checkpoint, no uncertain replay and the same deadline. |

The receipt binds the audit directory's canonical path identity and physical file identity. Replacing the directory changes its binding. The cooperating-writer threat model assumes authorized operators preserve records and excludes arbitrary administrative deletion. Consumed markers and attempt slots must be retained with their run evidence. There is no automatic purge and no unlimited retry. Do not reuse a run ID through a newly provisioned trust store.
