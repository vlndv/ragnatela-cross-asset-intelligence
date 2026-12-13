# Final engineering qualification and owner questions

**`R6_9_1_AUDIT_TRUST_QUALIFICATION_PARTIAL`**. Offline engineering tests passed. Actual host launch readiness is blocked and owner trust is `OWNER_PUBLIC_KEY_TRUST_PENDING`.

1. The exact principal for the historical extra Full Control grant is unresolved because the old receipt omitted its SID. Reopened directories currently grant unapproved write rights to `CodexSandboxUsers` and unresolved SIDs.
2. The sandbox group is a legitimate development principal. Its write rights fall outside the audit trust boundary. The other SIDs could not be verified.
3. The dedicated path is `%LOCALAPPDATA%\RAGNATELA\PreflightAudit-R6-9-1`.
4. Its protected DACL has explicit inheritable Full Control for the ordinary owner, LocalSystem and Built-in Administrators.
5. Inherited ACEs were excluded when creating the child directory. Its three explicit ACEs apply to new descendants.
6. The existing parent descriptor matched before and after. Ancestor handles and reparse checks guarded creation.
7. Windows ACL verification passed under the intended ordinary token.
8. The restricted account could not create audit receipts. Other interactive accounts were not individually tested.
9. A process holding ordinary owner, SYSTEM or administrative rights can alter files out of band. The application publishes without replacement. Independently anchored inventory hashes reveal edits to sealed records.
10. Four independent ordinary Windows processes published concurrently and all four receipts verified.
11. The signature scheme is RSA-PSS with SHA-256, 2,048/3,072/4,096-bit RSA and exponent 65537.
12. No owner fingerprint was independently confirmed.
13. There is no operational trusted public-key pin. Synthetic tests supply an explicit expected fingerprint.
14. Untrusted key substitution fails against the independently supplied pin. Deployment and rotation of an actual protected pin were not qualified.
15. Malformed signatures, changed signed payloads, mismatched pins and replayed consumed authorizations were rejected in tests.
16. No real private signing key was generated or accessed.
17. Both installed direct launch modes attested under the ordinary account on both Python versions during quiet samples.
18. Quiet direct discovery passed with CIM. Busy samples and the first nested sample denied unresolved identities. A repeat with a PowerShell file wrapper attested. Every ambiguous sample stayed denied.
19. Windows Time was synchronized in the ordinary sample with 0.0591106 seconds absolute offset and error 0.
20. Durable denials passed on the actual ACL, including concurrent publication and crash-before-publish handling.
21. Offline V7 adapter integration passed the synthetic credential gate and denial cases. Signed live entry remains unqualified.
22. Frozen V7 recovery and safe denial of consumed signed replay passed. Signed same-run continuation remains unqualified.
23. The original monotonic deadline and its application-level scope were preserved.
24. The 480-GET cap was preserved.
25. No real credentials were accessed.
26. No OANDA GETs were transmitted.
27. SQLite and scoped resource guards were preserved and their regressions passed.
28. Numerical certification was 74/74 per interpreter and historical evidence was preserved.
29. Each full Python suite passed 699 tests with one established skip.
30. The opt-in real-time lease test passed on both interpreters during the ordinary selection.
31. Packaging, Twine, installed-wheel imports and the qualification scans completed. The security report records existing static-analysis findings.
32. No qualified executable candidate exists. The local development commit is `4692f6671c5796c8ba84fde7fa5a358d04664038` and tree `7f5c2f2735374875236f3afab2813db5e2bcef1e`.
33. No new protocol fingerprint was frozen.
34. The research branch was not published.
35. Owner trust, reliable ordinary launcher attestation and signed adapter/recovery qualification still block actual readiness.
36. The owner must select a public verification key and independently confirm its canonical SHA-256. A separate owner-controlled setup decision is required if a new permanent key is necessary.
37. The system is not ready for a separately authorized experiment.
