# Versioned consent freshness

The prospective R6.9 contract accepts an offset-aware UTC approval timestamp written with Z or +00:00, at an age from minus 2 seconds up to but excluding 900 seconds. A 15-minute window covers a deliberate attended handoff without carrying consent indefinitely. The two-second future allowance matches the existing maximum accepted host-clock offset. It does not extend the elapsed 900-second age limit. This applies only to R6.9, not to a historical V7 approval.

The canonical signed mapping binds exact candidate, tree, engineering fingerprint, run ID, state and evidence roots, audit directory identity, ownership policy and the existing provider limits. Approval remains immutable. Verification requires an explicitly pinned public-key digest and an RSA-PSS SHA-256 signature. Native Windows CNG verifies the synthetic positive and negative signature cases. No actual owner trust anchor was provisioned, and the offline CLI does not accept an approval.

Pending, unsigned, wrong-key, expired, future, malformed and wrong-binding fixtures reject. Tests include the old 400-day approval age and a case that expires after resource acquisition. The signed timestamp is rechecked with latest current clock evidence at the credential boundary. [Windows CNG RSA](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.rsacng)
