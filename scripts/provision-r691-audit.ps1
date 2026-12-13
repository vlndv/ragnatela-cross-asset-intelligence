param([Parameter(Mandatory = $true)][string]$ExpectedOwnerSid)

$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$ownerSid = $identity.User.Value
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($ownerSid -ne $ExpectedOwnerSid -or $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) -or [Diagnostics.Process]::GetCurrentProcess().SessionId -eq 0) {
    throw 'PROVISIONING_WRONG_WINDOWS_CONTEXT'
}
$profileLocal = [Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)
if (!$profileLocal -or $profileLocal -ne $env:LOCALAPPDATA -or $profileLocal -notmatch '^[A-Za-z]:\\') {
    throw 'PROVISIONING_LOCAL_PROFILE_UNVERIFIED'
}
$parent = Join-Path $profileLocal 'RAGNATELA'
$path = Join-Path $parent 'PreflightAudit-R6-9-1'
$volume = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($path))
if ($volume.DriveType -ne 'Fixed' -or $volume.DriveFormat -ne 'NTFS') {
    throw 'PROVISIONING_REQUIRES_FIXED_NTFS'
}

Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static class R691AuditDirectory {
    [StructLayout(LayoutKind.Sequential)]
    private struct SecurityAttributes {
        public int Length;
        public IntPtr SecurityDescriptor;
        public int InheritHandle;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateFileW(string path, uint access, uint share,
        IntPtr attributes, uint disposition, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetFileInformationByHandleEx(SafeFileHandle handle,
        int informationClass, out ulong fileAttributesAndTag, uint size);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateDirectoryW(string path, ref SecurityAttributes attributes);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool ConvertStringSecurityDescriptorToSecurityDescriptorW(
        string sddl, uint revision, out IntPtr descriptor, IntPtr size);
    [DllImport("kernel32.dll")]
    private static extern IntPtr LocalFree(IntPtr memory);

    public static SafeFileHandle HoldOrdinaryDirectory(string path) {
        // FILE_READ_ATTRIBUTES; share read/write only; open the object itself, including reparse points.
        SafeFileHandle handle = CreateFileW(path, 0x80, 3, IntPtr.Zero, 3, 0x02200000, IntPtr.Zero);
        if (handle.IsInvalid) {
            int error = Marshal.GetLastWin32Error();
            handle.Dispose();
            throw new Win32Exception(error);
        }
        ulong info;
        if (!GetFileInformationByHandleEx(handle, 9, out info, 8) || (info & 0x410) != 0x10) {
            handle.Dispose();
            throw new InvalidOperationException("PROVISIONING_DIRECTORY_OR_REPARSE_CONFLICT");
        }
        return handle;
    }

    public static void CreateNew(string path, string sddl) {
        IntPtr descriptor;
        if (!ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, out descriptor, IntPtr.Zero))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        try {
            var attributes = new SecurityAttributes {
                Length = Marshal.SizeOf(typeof(SecurityAttributes)), SecurityDescriptor = descriptor
            };
            if (!CreateDirectoryW(path, ref attributes)) {
                int error = Marshal.GetLastWin32Error();
                if (error == 80 || error == 183)
                    throw new InvalidOperationException("PROVISIONING_CONFLICT");
                throw new Win32Exception(error);
            }
        } finally { LocalFree(descriptor); }
    }
}
'@

$chain = [Collections.Generic.List[string]]::new()
for ($item = [IO.DirectoryInfo]::new($parent); $item; $item = $item.Parent) {
    $chain.Add($item.FullName)
}
$chain.Reverse()
$handles = [Collections.Generic.List[IDisposable]]::new()
try {
    foreach ($ancestor in $chain) { $handles.Add([R691AuditDirectory]::HoldOrdinaryDirectory($ancestor)) }
    $parentAcl = Get-Acl -LiteralPath $parent
    $trusted = @($ownerSid, 'S-1-5-18', 'S-1-5-32-544')
    if ($parentAcl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $ownerSid) {
        throw 'PROVISIONING_PARENT_OWNER_UNVERIFIED'
    }
    foreach ($entry in $parentAcl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        # DELETE_CHILD, WRITE_DAC and WRITE_OWNER on the parent undermine isolation of child names.
        if ($entry.AccessControlType -eq 'Allow' -and $entry.IdentityReference.Value -notin $trusted -and
            ([int]$entry.FileSystemRights -band 0xC0040) -and !($entry.PropagationFlags -band 'InheritOnly')) {
            throw 'PROVISIONING_PARENT_NAMESPACE_UNSAFE'
        }
    }
    $sddl = "O:${ownerSid}D:P(A;OICI;FA;;;${ownerSid})(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
    [R691AuditDirectory]::CreateNew($path, $sddl)
    $handles.Add([R691AuditDirectory]::HoldOrdinaryDirectory($path))
    $acl = Get-Acl -LiteralPath $path
    $rawDacl = [Security.AccessControl.RawSecurityDescriptor]::new($acl.GetSecurityDescriptorBinaryForm(), 0)
    $entries = @($acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
    $distinctSids = @($entries | ForEach-Object { $_.IdentityReference.Value } | Sort-Object -Unique)
    if ($rawDacl.DiscretionaryAcl.Count -ne 3 -or !$acl.AreAccessRulesProtected -or !$acl.AreAccessRulesCanonical -or
        $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $ownerSid -or
        $distinctSids.Count -ne 3 -or $entries.Count -ne 3) { throw 'PROVISIONING_ACL_UNVERIFIED' }
    foreach ($entry in $entries) {
        if ($entry.IdentityReference.Value -notin $trusted -or $entry.IsInherited -or
            $entry.AccessControlType -ne 'Allow' -or [int]$entry.FileSystemRights -ne 0x1F01FF -or
            [int]$entry.InheritanceFlags -ne 3 -or [int]$entry.PropagationFlags -ne 0) {
            throw 'PROVISIONING_ACL_UNVERIFIED'
        }
    }
    if ((Get-Acl -LiteralPath $parent).Sddl -ne $parentAcl.Sddl) { throw 'PROVISIONING_PARENT_DACL_CHANGED' }
    $observed = [pscustomobject]@{
        schema = 'RAGNATELA_R6_9_1_AUDIT_PROVISIONING_V1'
        result = 'DEDICATED_DACL_VERIFIED'
        observed_utc = [DateTime]::UtcNow.ToString('o')
        directory = '%LOCALAPPDATA%\RAGNATELA\PreflightAudit-R6-9-1'
        session = [Diagnostics.Process]::GetCurrentProcess().SessionId
        elevated = $false
        protected_dacl = $true
        explicit_full_control = @('ORDINARY_OWNER', 'LOCAL_SYSTEM', 'BUILTIN_ADMINISTRATORS')
        parent_descriptor_unchanged = $true
        reparse_points = $false
    }
    $observed | ConvertTo-Json -Compress
} finally {
    for ($index = $handles.Count - 1; $index -ge 0; $index--) { $handles[$index].Dispose() }
}
