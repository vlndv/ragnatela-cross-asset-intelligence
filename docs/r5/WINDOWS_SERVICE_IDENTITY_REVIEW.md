# Windows Service Identity Review

Status: `WINDOWS_SERVICE_CONFIGURATION_REVIEW_PASS` and
`WINDOWS_SERVICE_ACCOUNT_NOT_PROVISIONED`.

The reviewed model uses a new non-administrator local/domain user SID beginning `S-1-5-21-`, never
LocalSystem/LocalService/NetworkService. Grant that identity read/execute only on the installed
package, modify only on dedicated state/log/backup directories, and no access to unrelated projects.
Store the OANDA token in a user-scoped secret mechanism or protected environment outside arguments,
XML, logs, and evidence. Deny interactive/admin membership where operationally feasible. The owner
must provision and ACL this identity; R5 created no account and changed no permission.
