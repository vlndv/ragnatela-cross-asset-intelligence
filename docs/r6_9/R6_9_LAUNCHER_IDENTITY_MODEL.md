# Launch identity model

| Entry point | Verified inputs | Rejection conditions |
| --- | --- | --- |
| Installed console | Exact console executable link, exact console worker argv, Python image and redirector when present, bound run/root, immediate shell boundary | Missing parent, mismatched image, arguments, path or creation time |
| Package module | Exact Python `-m ragnatela` entry, original runtime args, OS-observed executable, required parent and redirector | Module/argv mismatch, missing required ancestry, or reused PID |
| Explicit absolute executable path | Same console or module contract. Absolute paths are compared to the Windows-observed images and canonical run root. | Relative or contradictory identity cannot override the native record |
| Virtual-environment redirector | Both redirector and base process, original arguments, parent creation order, runtime/base identities. V5 external redirects also require matching session and adjacent venv home. | Missing corroboration remains ambiguous |
| PowerShell | Immediate exact boundary may be an accepted helper. An additional shell is never excluded solely because it looks like PowerShell. | Unrecognized competing or incomplete chain still blocks |
| Package installation and source runtime | Git commit/tree and clean code paths, byte-for-byte Git blob IDs for all runtime Python files, module origins under the verified package and expected file inventory | Dirty executable checkout, shadowed module origin, missing or changed package file |
| Diagnostic helper | Existing provider accepts only the exact child it created with matching PID, parent, image and fixed argument vector | A different helper or ambiguous identity remains in the existing model |

Runtime self-reported `sys.orig_argv` and interpreter values are checked against provider command-line evidence and native observations. Windows token information comes from the current token and session APIs. Audit output keeps OS-backed identity categories, PID, creation time, parent linkage, session/integrity and path digests, plus the runtime source digest. Git binds the local on-disk runtime files. This is not a memory attestation or proof against arbitrary same-account code injection.

The sole new CLI route is an offline diagnostic. It has no authorization input, credential loader or transport callback. The prospective ordering function below it is tested with synthetic callbacks only.
