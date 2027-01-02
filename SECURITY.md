# Security policy

## Supported versions

OrateLoop is in active development and has no released versions yet. Fixes and security patches are applied on the `main` branch on a best-effort basis.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub Security Advisories:

<https://github.com/souryacodes/orateloop/security/advisories/new>

If private reporting is unavailable, open a minimal public issue asking the maintainer for a private channel; do not include exploit details, keys, transcripts or personal data in the issue.

Please include:

- affected version or commit,
- steps to reproduce,
- impact,
- any suggested fix.

## Security model and scope

OrateLoop is a local learning prototype, not a multi-tenant hosted service.

- The default server binds to `127.0.0.1` in the documented commands.
- There is no account login. A random browser-generated `user_id` scopes SQLite rows.
- `DELETE /api/user/{user_id}` is unauthenticated and trusts the supplied `user_id`. Do not expose this endpoint to untrusted users without putting authentication and authorization in front of it.
- API keys belong only in `.env`. The file is ignored by git, and `.env.example` contains no secrets. Never paste keys into issues, screenshots or logs.
- No audio or transcripts are stored in SQLite. Browser speech recognition sends audio to Google for transcription. See the privacy section of the README.
- The app works without any API key using deterministic rule-based logic. Missing or failing external calls must never block scoring or record a false outcome.

Please do not test against other people's data or run volumetric traffic against public deployments.
