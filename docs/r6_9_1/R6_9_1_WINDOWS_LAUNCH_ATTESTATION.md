# Windows launch attestation

The intended ordinary Windows account was observed in session 1 at medium integrity (RID 8192), without elevation. Using the installed wheel, direct module and installed console invocations on Python 3.11 and 3.14 all attested with the exact development Git tree in quiet trials. All four recorded `PREFLIGHT_INCONCLUSIVE` with reason `OFFLINE_DIAGNOSTIC_ONLY`. These observations occur before authorization. The initial and busy ordinary attempts returned `PROCESS_IDENTITY_UNRESOLVED` with `CIM:OK`. One nested PowerShell attempt denied on process identity with two `VERIFIED_EXIT` observations. A repeat using a PowerShell file wrapper attested at 19:25:33 UTC. Each ordinary attempt produced a durable sanitized receipt. Private process detail remains outside Git.

The verified file manifest hashes 116 archived source, test, script and configuration blobs against the Git tree. Wheel and sdist each matched all 71 runtime Python members.
