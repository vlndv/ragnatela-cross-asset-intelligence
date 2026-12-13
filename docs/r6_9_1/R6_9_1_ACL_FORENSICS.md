# Audit-directory ACL forensics

The historical R6.9 probe recorded an unnamed extra effective Full Control grant in three directory categories. It retained no SID for that ACE. The exact historical identity is therefore unverified. Two preserved R6.9 temporary audit directories could be reopened. Current ACLs on both showed these explicit distinctions.

| Principal | Effective ACE in the preserved samples | Current policy |
| --- | --- | --- |
| Ordinary owner, local SID ending in 1001 | Inherited Allow, Full Control `0x1F01FF` | Trusted |
| LocalSystem `S-1-5-18` | Inherited Allow, Full Control `0x1F01FF` | Trusted service identity |
| Built-in Administrators `S-1-5-32-544` | Inherited Allow, Full Control `0x1F01FF` | Trusted local administrators |
| `CodexSandboxUsers`, local SID ending in 1002 | Inherited Allow, `0x1301BF` | Untrusted for writing audit evidence |
| Three unresolvable SIDs | Each inherited Allow, `0x1301BF` | Untrusted for lack of independently verified identity |

Every ACE shown had object and container inheritance and applied to its directory. The additional current grants include file creation and data modification. The historical validator rejects any Allow ACE outside the owner, SYSTEM and Administrators set. The sandbox group may legitimately hold permissions on shared development paths. The audit threat model excludes it from the evidence boundary. A grant to that group is sufficient for the observed policy failure. The current evidence does not tie it to the historical report's unnamed Full Control grant.

The new validator requires a canonical protected DACL with exactly the three explicit Allow ACEs documented above. Unexpected Allow, Deny, owner, inheritance and reparse evidence fail closed. Exact SID and mask matching avoids having to infer effective access from an arbitrary mixture of group and Deny rules. The runtime account and parent descriptor were examined under the ordinary token. Elevated administrators, LocalSystem and the directory owner retain privileged control. [Microsoft file security and access rights](https://learn.microsoft.com/en-us/windows/win32/fileio/file-security-and-access-rights).
