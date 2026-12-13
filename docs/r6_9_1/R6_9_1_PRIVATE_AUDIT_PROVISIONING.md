# Dedicated audit directory

`%LOCALAPPDATA%\RAGNATELA\PreflightAudit-R6-9-1` was absent before provisioning. The existing application-data parent was on fixed NTFS. The guarded script compared the ordinary account SID to the expected owner, checked ancestors via open handles and rejected reparse points. It rejected unsafe parent namespace grants for unapproved principals. The directory was created with its protected DACL as part of the native create operation. It was reopened and checked for canonical owner, ACEs and inheritance flags. A second call returned `PROVISIONING_CONFLICT` and preserved the existing directory. [Microsoft CreateDirectoryW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createdirectoryw).

The dedicated directory has exactly three explicit inheritable Full Control ACEs for the ordinary owner, LocalSystem and Built-in Administrators. The parent descriptor matched before and after. The restricted Windows account could not create an audit file. The directory was independently checked under the ordinary account. No permissions outside the dedicated directory were changed.

The reproducible script is `scripts/provision-r691-audit.ps1`. It only provisions the fixed new directory and requires the expected ordinary owner SID. It treats any existing destination as a conflict. The actual directory is already provisioned.
