# R6.5 Owner Decision Register

| Decision | Current state | Required owner action |
|---|---|---|
| Accept engineering preparation | Ready | Review candidate and evidence package |
| Authorize proposed live A/B | Not authorized | Separately change receipt to `AUTHORIZED` and provide aware timestamp |
| Use practice credential | Not authorized | Approval applies only after all preflight gates |
| Alter 30-minute/480-GET protocol | Not authorized | Create new protocol version and receipt |
| Run a 24-hour study | Not authorized | Separate endurance authorization |
| Enable persistent production policy | Not authorized | Requires sufficient live mechanical and reliability evidence plus deployment approval |
| Merge to main | Not authorized | Separate post-qualification decision |

The exact live authorization must bind run `R6-5-LIVE-AB-PROPOSED-001`, candidate `e24abbbc3474a29f199da34a106e072afb9a6c15`, tree `d39e48529bde10d46181f72c8cb2646598196b5a`, protocol fingerprint `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f`, the published root identities, Credential Manager source, two instruments/M5, both policies, 1,800 seconds, 480 GETs, three retries, stop/recovery policy, USD 0 and trading authority NONE.
