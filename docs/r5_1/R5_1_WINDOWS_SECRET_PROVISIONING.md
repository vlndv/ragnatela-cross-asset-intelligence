# R5.1 Windows Secret Provisioning

## Current interactive owner-controlled setup

Run the following in the same Windows identity that will run RAGNATELA. The `/pass` form prompts
securely; never append the token to the command:

    cmdkey.exe /generic:RAGNATELA/OANDA/PRACTICE /user:RAGNATELA-OANDA-PRACTICE /pass

Then select the non-secret source metadata in the collector process:

    $env:RAGNATELA_OANDA_CREDENTIAL_SOURCE = 'WINDOWS_CREDENTIAL_MANAGER'
    $env:RAGNATELA_OANDA_CREDENTIAL_TARGET = 'RAGNATELA/OANDA/PRACTICE'
    ragnatela provider-check --provider oanda --read-only

Proceed only if the diagnostic reports credential present YES, practice environment, authentication
PASS, both entitlements PASS and endpoint qualification PASS. It must not print any secret.

Rotation overwrites the same generic target via the prompted command, re-runs provider-check, then
restarts the bounded collector. Revocation deletes only that exact target:

    cmdkey.exe /delete:RAGNATELA/OANDA/PRACTICE

## Future dedicated identity

Credential Manager is per-user. After separate approval creates the least-privilege service
identity, provision the same exact target while running as that identity; do not copy the current
user's vault or put the token in Task Scheduler XML. Grant that identity only package read/execute
and dedicated state/log/backup modify access. The current interactive identity is non-administrator;
no service identity or ACL was created in R5.1.
