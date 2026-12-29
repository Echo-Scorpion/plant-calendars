# Security policy

## Report a vulnerability privately

Use [GitHub's private advisory form](https://github.com/Echo-Scorpion/plant-calendars/security/advisories/new)
or choose **Security → Report a vulnerability** in the repository.
If the form is unavailable, open a public issue asking only for a private reporting
channel. Keep the details private until a channel is available.

Include the affected revision or package version, Python and operating system,
impact, and a minimal synthetic reproduction. Remove credentials, personal data,
customer identifiers and actual operational records. Keep sensitive details out
of public issues, pull requests and logs.

## Scope

Reports about the current main branch, CLI, build process and replay format are
welcome. There is no maintained older release line. Include the original engine
version for replay issues.

Use trusted packets and archives. Records contain the visible policy, operational
inputs, zone bytes and explanation. Store them with appropriate access controls.
A record digest detects changes but does not prove who created the record.
The library does not isolate untrusted inputs or enforce resource limits for a
network service.
