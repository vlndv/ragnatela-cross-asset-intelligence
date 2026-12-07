# R6.4 Diagnostic Schema

## Request fields

The existing request ledger retains provider, endpoint class, method, UTC start/finish, outcome, HTTP status, byte and record counts, retry count, rate-limit state, expenditure and data quality.

The bounded `details` object adds, when available:

| Field | Meaning |
|---|---|
| `request_chain_id` | collector run identity, printable and at most 200 characters |
| `attempt_number` | collector attempt 0–3, written by the service |
| `sanitized_path` | allow-listed path only, no query credential |
| `instrument`, `granularity` | safe request classification |
| `connection_policy` | `PER_REQUEST` or `PERSISTENT_EXPERIMENTAL` |
| `connection_generation` | successful connection generation |
| `connection_reused` | whether this call began with an eligible established connection |
| `connection_recreated`, `recreation_reason` | establishment following an invalidation |
| `connection_establishment_duration_ms` | monotonic connect duration when measured |
| `request_duration_ms` | monotonic entire transport call duration |
| `server_directed_close` | response requested/non-reusable close |
| `status_code`, `failure_class`, `error_type` | layer-correct failure facts |
| `provider_request_id`, `retry_after` | sanitized response headers when supplied |

Header values are stripped, limited to 200 printable ASCII characters, and omitted otherwise. Authorization, access token, raw account identifiers, full sensitive URLs and raw candle bodies are never recorded. A response status is never reclassified because diagnostics failed to supply an optional header.
