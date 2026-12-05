# R6 Owner Decision Register

| Decision | State | Authority required |
|---|---|---|
| 24-hour run | NOT AUTHORIZED | Separate receipt matching the frozen gate |
| Dedicated service account creation | NOT AUTHORIZED | Owner/admin |
| ACL changes | NOT AUTHORIZED | Owner/admin |
| Task Scheduler registration/enabling | NOT AUTHORIZED | Owner/admin |
| Automatic startup | NOT AUTHORIZED | Owner/admin |
| Reboot/logout/Windows Update/sleep tests | NOT AUTHORIZED | Owner-controlled test window |
| VPS deployment/public API | NOT AUTHORIZED | Separate deployment/security review |
| Broker execution | NONE | Out of scope |
| Paid services | PROHIBITED | Zero-expenditure boundary |

Engineering preparation, secret-safe read-only provider verification, offline failure injection,
and one bounded smoke are authorized by task `RAGNATELA_R6_24H_ENDURANCE_WINDOWS_READINESS`.
