# Security Policy

## Supported Use

ScholarHunt is a local research workflow tool. It should be used to discover legal open-access copies, organize academic metadata, and manage personal research downloads.

## Do Not Commit

Never commit:

- API keys
- Browser cookies
- Personal databases
- Downloaded PDFs
- `.env` files
- Virtual environments

The repository `.gitignore` is configured to exclude these by default.

## Reporting Issues

If you find a security issue, please open a GitHub issue with a minimal description and avoid posting secrets, cookies, or private URLs.

## Access And Paywalls

ScholarHunt does not bypass paywalls. If a source requires login, subscription, institution access, or a human verification flow, the app should report that clearly instead of attempting to evade it.
