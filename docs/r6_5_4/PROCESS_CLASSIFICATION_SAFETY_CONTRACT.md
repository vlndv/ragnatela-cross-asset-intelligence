# V5 process classification safety contract

1. Enumerate with documented Toolhelp before and after a fixed read-only
   Win32_Process query. CIM is primary. Only explicit denial or unavailability
   allows WMI. An owned PowerShell query helper is accounted for only by its
   real child handle and PID, fixed command, verified executable and parent,
   and completed exit. Other disappearing relevant processes block.
2. Corroborate the PID, parent, physical image and creation timestamp across
   native and provider evidence. Exact native FILETIME ticks and known session
   must not change between observations. Record the backend and provenance by
   PID. Reject unknown or conflicting evidence before applying exemptions.
3. Verify the RAGNATELA self chain against actual runtime identity, the complete
   argument vector, exact run/root binding and chronological parent links.
   Only attested launcher-chain members can be helpers.
4. For a different Python process, reconcile any alias with its actual immediate
   parent, same session, matching argument tail and a readable venv home matching
   the worker's base image. A module with a dotted Python identifier or a supported
   absolute script form can establish a structured unrelated entry. Opaque code
   inputs and unresolved root flags remain ambiguous. The exact recognized
   collector parser takes precedence.
5. Inspect the target SQLite ownership state independently. A live same-root
   collector or fresh authoritative owner blocks. Neither a name match nor a
   non-collector result grants database write authority.

The frozen V4 fail-closed points were discovery failure, missing current
process, duplicate PID, missing executable or command line, image/argv mismatch,
required wrong/missing/later parent, bad command/root binding, competing collector,
and active/unreadable ownership. V5 retains these protections, adds corroboration,
and resolves only a narrowly evidenced alias.

Cross-snapshot validation cannot atomically freeze the host process table;
new processes can start afterward. This is why SQLite remains the write fence.
The diagnostic native command-line query is not an alternate admission API.
