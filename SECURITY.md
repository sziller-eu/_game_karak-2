# Security policy

## Reporting privately

Do not publish suspected vulnerabilities, exploit steps or sensitive evidence in an issue, pull request or discussion.

Use GitHub's [Security page](https://github.com/sziller-eu/_game_karak-2/security) and its private vulnerability reporting option if enabled. If it is not, contact the Project Owner (`@sziller`) through an established private channel. If you know of none, open an issue asking for a private contact route **without** any details, affected endpoints, credentials or evidence. No security email or response time is promised.

Include the affected revision or version, environment, a short reproduction with synthetic data, likely impact and any mitigation. Never include a real token, password, key, private server information or personal data.

## Boundaries

In scope: the HTTP API, application authentication and the game-creation policy, participant tokens, seat and command authorization, revision handling, input validation, information disclosed by errors and projections, browser-facing code, dependencies, deployment configuration and logging. Report vulnerabilities wholly in an external project to its maintainer.

Properties of the current design that are not protections (see [session and lifecycle API](docs/session-api.adoc)):

- With `KARAK2_APP_AUTH=disabled`, every client that can reach the server may use it. No authentication provider ships yet, so `required` refuses to start.
- `trusted_lan` trusts every device that can reach the server. Never expose it to the internet.
- The `local_operator` creation policy is not authorization for deployments behind a reverse proxy.

Rules:

- Test only in explicitly authorized, isolated environments with disposable identities and secrets. Never test a live deployment or contact other devices without the operator's permission.
- Real environment files, keys, tokens and sensitive logs stay out of Git, issues, PRs, AI contexts and screenshots. Redact before sharing diagnostics.
- The owner must approve any change to authentication or security contracts, public exposure, transport, credential handling or external infrastructure. Treat a discovered secret as an incident: stop, report privately, arrange rotation with its owner, and do not rewrite shared history on your own.

The [governance policy](GOVERNANCE.md) sets authorization limits and [docs/index.adoc](docs/index.adoc) lists the technical references.

## Supported versions

Karak 2 is pre-alpha. No security-support window or release SLA has been adopted. State the affected branch and revision in every report.
