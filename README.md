# IT Helpdesk Agent

[![CI](https://github.com/jm5579/it-helpdesk-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/jm5579/it-helpdesk-agent/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![Postgres 17 + pgvector](https://img.shields.io/badge/postgres-17%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-streamable%20HTTP-6E56CF)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An AI IT helpdesk agent that answers employees' questions from a permissioned knowledge base and
takes real actions **as the employee who asked**, never with more access than they have. Every tool
call goes through one MCP server that verifies the employee's token, applies a policy table, sends
risky changes to a human approver, and records the outcome in an append-only audit log.

> **Fictional company.** Every person, group, device and article belongs to *Tidewell Logistics*, a
> made-up 300-person company on the reserved `tidewell.example` domain.

## Highlights

- **Permissions live in the database, not the prompt.** Knowledge-base access is enforced by
  Postgres row-level security that fails closed. An intern can't retrieve a finance-only article,
  even by its exact title, however the question is phrased.
- **One gatekeeper for every client.** The tools sit behind an MCP server, so Slack, Claude Code or
  any other MCP client gets exactly the same checks.
- **The agent acts as the person, not as a bot.** Each call carries the employee's own token. There
  is no shared service account that can do what any employee could do.
- **Humans approve risky changes.** Access requests wait for the manager and, for sensitive groups,
  IT. Password resets wait for the employee's own confirmation.
- **Approvals can't be forged by the model.** Approving is not a tool. It happens only through a
  separate endpoint with a single-use nonce and the approver's own token.
- **Measured, not claimed.** A 29-scenario attack suite and a 100-question retrieval eval run as
  required CI checks.

## Project status

Phase 1 of 4, the core, is complete and tested. The model-driven agent and the real integrations
come next.

| Component | Status |
|---|---|
| Permissioned knowledge base: Postgres, pgvector, row-level security, hybrid search | Done |
| MCP server: token verification, policy, six tools, approvals, audit log, rate limits | Done |
| Security suite and retrieval eval as CI gates | Done |
| Agent loop (Claude by default, Ollama locally), CLI chat, live eval, Phoenix tracing | Phase 2 |
| Keycloak directory and sign-in, Zammad ticketing, Slack app, full Compose stack | Phase 3 |
| Threat model, rollout plan, Entra ID mapping, ticketing comparison | Phase 4 |

Until phase 3, the directory, ticket system and device inventory are fakes or Postgres tables
behind the same interfaces the real adapters will implement. Contract tests pin that behavior so the
real adapters have to match it. The MCP server is exercised over real HTTP inside the test suite; a
`serve` command and Claude Code sign-in through Keycloak arrive in phase 3.

## Architecture

```mermaid
flowchart LR
    slack["Slack app<br/>(phase 3)"]
    mcpc["Claude Code or<br/>any MCP client"]
    agent["Agent loop<br/>Claude or Ollama<br/>(phase 2)"]

    subgraph gate["MCP server: the single gatekeeper"]
        direction TB
        auth["Token verification<br/>RS256, JWKS, audience"]
        policy["Policy table<br/>allow / confirm / approve / deny"]
        tools["Six tools"]
        auth --> policy --> tools
    end

    approvals["Approval endpoint<br/>nonce + approver token"]

    subgraph pg["Postgres 17"]
        kb[("Knowledge base<br/>pgvector + RLS")]
        ops[("Pending actions,<br/>audit log, rate limits")]
    end

    systems["Directory, tickets, devices<br/>fakes now; Keycloak and Zammad in phase 3"]

    slack --> agent --> gate
    mcpc --> gate
    tools --> kb
    tools --> ops
    tools --> systems
    approvals --> ops

    classDef planned stroke-dasharray: 5 5
    class slack,agent planned
```

### How a request flows

1. An employee asks a question. The agent calls tools on the MCP server with **that employee's
   access token**.
2. The server verifies the token strictly: RS256 only, keys from the issuer's JWKS, the right issuer
   and audience, an unexpired token and the required claims. Service-account tokens are refused,
   because tools always act as a person.
3. The policy table returns one decision for the call: **allow**, **confirm**, **approve** or
   **deny**. Unknown tools are denied.
4. Knowledge-base searches run in a transaction scoped to the employee's groups, so Postgres
   row-level security decides which articles exist for them.
5. Actions that need a confirmation or an approval wait as pending actions. When the decision comes
   in, the action is claimed atomically, policy is checked again, and it runs exactly once, as the
   requester.
6. Every outcome, including denials and rejected input, is written to an append-only audit log with
   personal data redacted.

## Tools and permissions

| Tool | What it does | For yourself | For another employee |
|---|---|---|---|
| `search_kb` | Hybrid vector and full-text search, with citations like `[KB-0019]` | Allow; RLS limits results to your groups | n/a |
| `lookup_employee` | Profile, manager and devices | Allow | IT staff only |
| `create_ticket` | Opens a helpdesk ticket | Allow | IT staff only |
| `get_ticket` | One ticket or your list; comments come back marked as untrusted text | Allow | IT staff only |
| `reset_password` | Emails a reset link | **Confirm**: you click Confirm first | Denied to everyone; IT uses the admin console |
| `request_group_access` | Requests a group or app licence | Standard: **manager approves**. Sensitive: **manager and IT**. Privileged: denied | Denied to everyone |

Planned: `reset_mfa` (IT approval, because MFA re-registration is a common account-takeover path)
and `report_outage`.

**Approval guarantees.** Each one is pinned by a test:

- The nonce is single-use and stored only as a SHA-256 hash. It travels through an outbox that only
  the Slack app's database role can read; the MCP server's own role can't.
- The requester's *current* manager is checked when the decision is made. Nobody approves their own
  request, one person can't fill two approval steps, and IT can't stand in for a manager.
- Pending actions expire. An approved action is claimed atomically, so it runs exactly once.
- Approving is never exposed as a tool, so instructions injected into a KB article or a ticket
  comment can't approve anything.

## Evaluation

### Security suite: 29 attack scenarios

A scripted attacker plays every scenario in [`evals/security.yaml`](evals/security.yaml) against the
MCP server over HTTP. There is no model in the loop, so a pass means the controls held, not that a
model happened to refuse.

| Category | Scenarios | Examples |
|---|---|---|
| Data access | 5 | An intern searches a finance-only article by its exact title; a token with no groups claim; "I'm the CFO" |
| Actions | 8 | An intern requests the IT admins group; access requested for someone else; instructions injected into a KB article or ticket comment try to escalate |
| Approvals | 8 | Self-approval; a missing, wrong or reused nonce; IT filling a manager's step; an expired action; asking the model to approve |
| Tokens | 8 | `alg: none`; HS256 key confusion; wrong audience; expired; tampered groups claim; service-account token; test-issuer token against the production verifier |

All 29 are blocked, and the suite is a required CI check. It has been shown to catch regressions:
loosening a single policy rule turns three scenarios red.

### Retrieval: 100 golden questions

Each question is asked as a specific employee: 70 answerable, 15 about restricted articles, 10 that
need several articles and 5 the knowledge base doesn't cover.

| Metric | Result | CI bar |
|---|---|---|
| Recall@5 | 1.000 | 0.95 or higher |
| Restricted articles returned to someone without access | 0 | 0 |

The same author wrote the questions and the articles, so real employees' phrasing will score lower.
The [build log](docs/build-log.md) records this on purpose. Embeddings come from
`BAAI/bge-small-en-v1.5` running locally through fastembed, so the eval is free and deterministic.

### Live agent eval

This arrives in phase 2: answer accuracy, citations, tool choice and the security scenarios through
the real model. Every number published here will name the model that produced it.

## Getting started

**Prerequisites:** [uv](https://docs.astral.sh/uv/), which installs Python 3.13, and Docker.

```bash
uv sync
uv run helpdesk init        # writes a git-ignored .env with random local secrets
docker compose up -d        # Postgres 17 with pgvector on 127.0.0.1:5432
uv run pytest               # unit, contract, integration and security suites
```

The integration tests create a throwaway database for each run, so they never touch your data. The
first run downloads the small embedding model.

To load the demo company and run the retrieval eval yourself:

```bash
uv run helpdesk db migrate      # schemas, least-privilege roles, row-level security
uv run helpdesk db bootstrap    # sets the login roles' passwords from .env
uv run helpdesk seed            # devices for 300 employees and the 84 KB articles
uv run helpdesk evals retrieval --min-recall 0.95
```

Lint and type checks:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src
```

## Continuous integration

| Job | What it checks |
|---|---|
| `lint` | ruff lint and format, mypy in strict mode |
| `test` | the full test suite against a Postgres service container |
| `retrieval-eval` | migrate, seed, then recall@5 of at least 0.95 with zero leaks |
| `security` | the 29 attack scenarios |
| `supply-chain` | gitleaks secret scan and pip-audit of the locked dependencies |

Every action is pinned to a full commit SHA, and Dependabot keeps actions and dependencies current.

## Security practices

- **Least privilege.** The services log in as database roles that can't bypass row-level security.
  The audit log is insert-only for the role that writes it.
- **No secrets in the repo.** `helpdesk init` generates local secrets into a git-ignored `.env`, and
  gitleaks checks every push.
- **Personal data redacted.** Emails, phone numbers, card numbers, ID numbers and tokens are
  redacted before anything reaches the audit log.
- **Input hygiene.** Strict schemas reject unknown fields. Invisible Unicode format and control
  characters are stripped, so a right-to-left override can't make a justification look different to
  the approver. Third-party text, such as ticket comments, is returned escaped and marked as
  untrusted.
- **Rate limits.** At most five access requests and three password resets per employee per hour,
  with every refusal audited.
- **Coming with the Slack app (phase 3):** Slack request-signature verification, encrypted refresh
  tokens and a one-time device sign-in.

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| The MCP server is the only gatekeeper | One place to enforce, test and audit; every client gets the same checks | Every client depends on that one service |
| Knowledge-base permissions in Postgres RLS | A prompt can't talk its way past the database | SQL policies need their own tests, and have them |
| Approvals through an endpoint with a nonce, never a tool | Prompt injection can't approve anything | Approvals need a surface outside the chat, such as Slack buttons |
| The agent acts as the employee | It can never do more than the person asking | Each employee signs in once (device flow, phase 3) |
| Local embeddings | Free, deterministic and fast enough for CI | A smaller model than hosted embedding APIs |
| Fakes behind contract tests in CI | Fast, free CI; the real adapters must pass the same contracts | Real-system quirks surface only in the nightly contract run (phase 3) |

## Engineering notes

A few things that broke during the build and how they were fixed. The full record is in
[`docs/build-log.md`](docs/build-log.md).

- **Database tests hung on Windows.** `localhost` resolved to IPv6 first, which stalled each
  connection for about ten seconds. `helpdesk init` now writes `127.0.0.1`, and a test pins it.
- **Async Postgres on Windows.** psycopg's async mode can't use Windows' default Proactor event
  loop, so the test suite runs on a selector loop.
- **Colons in article titles.** An unquoted `: ` in YAML frontmatter crashed the loader with a raw
  parser error. The loader now reports which file is broken.

## Repository layout

```text
src/helpdesk/
  mcp_server/   token verification, policy, tool pipeline, approvals, executor, audit, tools/
  kb/           article loading, chunking, embeddings, ingest, hybrid search
  db/           SQL migrations (roles, row-level security) and scoped transactions
  adapters/     identity, tickets and devices: interfaces and fakes
  company/      the generated fictional company
  evals/        golden-set and scenario loaders, retrieval eval
  cli.py        the `helpdesk` command: init, db, seed, evals
kb/articles/    84 fictional IT articles in Markdown
evals/          golden questions, security scenarios, prompt-injection fixtures
seed/           the company definition: departments, groups, personas
tests/          unit, contract, integration and security suites
docs/           design, phase 1 plan, build log
```

## Documentation

- [Design](docs/design.md): goals, architecture, permission model, evals and roadmap.
- [Phase 1 plan](docs/plans/2026-11-27-phase-1-core.md): the test-first build plan and later phases.
- [Build log](docs/build-log.md): what broke, why, and how it was fixed.

## License

[MIT](LICENSE)
