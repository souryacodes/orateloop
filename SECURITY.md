# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| `1.0.x` | Yes |
| Earlier commits | Best effort only |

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

OrateLoop is designed as a local learning app, not a multi-tenant hosted service.

- The default server binds to `127.0.0.1` in the documented commands.
- There is no account login. A random browser-generated `user_id` scopes SQLite rows.
- `DELETE /api/user/{user_id}` is unauthenticated and trusts the supplied `user_id`. Do not expose this endpoint to untrusted users without putting authentication and authorization in front of it.
- The Groq API key belongs only in `.env`. The file is ignored by git, and `.env.example` contains no secrets. Never paste keys into issues, screenshots or logs.
- No audio or transcripts are stored in SQLite. Browser speech recognition sends audio to Google; when Groq feedback is enabled, transcript text is sent to Groq. See the privacy section of the README.
- The app works without a Groq key using deterministic rule-based fallback. Missing or failing LLM calls must never block scoring or record a false outcome.

Please do not test against other people's data or run volumetric traffic against public deployments.
