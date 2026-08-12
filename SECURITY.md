# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 1.x     | ✓ Yes     |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, contact the maintainers directly via GitHub private messaging or email (listed in the repository).

Include:
- A description of the vulnerability
- Steps to reproduce
- Potential impact
- Suggested fix (if you have one)

We will respond within 48 hours and aim to release a patch within 7 days for confirmed issues.

## Security Considerations

### Credentials
- Never commit `.env` or `secrets/` to version control
- Both paths are in `.gitignore`
- Rotate `SECRET_KEY` and `ADMIN_PASSWORD` before production use

### Network
- The server listens on `0.0.0.0` by default (accessible on LAN)
- For internet-facing deployments, place behind a reverse proxy with HTTPS
- Consider firewall rules limiting access to trusted IP ranges

### Data
- Attendee PII is stored locally in SQLite only
- Logs mask phone numbers and emails
- No data is sent externally by this application

### Admin access
- Protected by SHA-256-hashed password comparison using `hmac.compare_digest`
- Sessions expire after `SESSION_EXPIRE_HOURS` (default 8 hours)
- Session tokens are signed with `SECRET_KEY`

### SQL injection
- All database queries use parameterised statements
- No string concatenation in SQL paths
