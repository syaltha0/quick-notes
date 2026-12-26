# Security

Please report security problems through a [private advisory](https://github.com/syaltha0/quick-notes/security/advisories/new), not a public issue. Describe the steps and the version you use. Never include real notes or passwords.

Only the latest release receives fixes.

## What Quick Notes protects

- The Nextcloud app password is kept in Windows Credential Manager or the Linux Secret Service. It is never written to a file or a log.
- Connections use HTTPS with certificate checks. Redirects are refused, so the login never reaches another server.
- Notes can only be written inside the folder you choose. Links that lead out of it are refused.
- A note that changed elsewhere is never overwritten.
- Updates come only from this repository's releases. A download is used only when its SHA-256 matches the one GitHub publishes.
- The log leaves out note text, note names, server addresses and logins.
- Commands from other processes are accepted only from your own user account.

## What it does not protect

Settings, drafts and entries waiting for a connection are plain files, also in a portable copy, readable by anyone who can use your account. Your notes are as private as the folder or server that holds them.
