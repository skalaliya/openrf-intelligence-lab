# Security and responsible use

## Supported versions

Only the latest commit on `main` is supported.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting (repository **Security** tab → "Report a
vulnerability"). Do not open a public issue for security problems. I aim to acknowledge reports
within a week.

Relevant reports include:

- vulnerabilities in the API server (for example path traversal when opening recordings, or
  unsafe deserialisation);
- dependency vulnerabilities that affect this project;
- anything in the code or documentation that could enable harm contrary to
  [docs/safety.md](docs/safety.md), such as a path to transmission or to decoding third-party
  communications.

## Deployment note

`openrf serve` is a development server for a single local user. It binds to `127.0.0.1` by
default and has no authentication. Do not expose it to a network.
