# IT Helpdesk Agent

An AI IT helpdesk agent for Tidewell Logistics, a **fictional** 300-person company. Employees ask it
questions in Slack; it answers from a permissioned knowledge base and takes real actions as the
employee who asked — with approvals in Slack for risky changes and an append-only audit log of every
step. Its tools sit behind an MCP server that authorizes each user, so they work from any MCP client.

**Status: work in progress.** The design is in [docs/design.md](docs/design.md).

## Status: phase 1 (core) done

What's built and proven by tests so far, with no model and no paid API calls:

- **Permissioned knowledge base.** 84 fictional IT articles in Postgres with pgvector. Row-level
  security fails closed: a query without an employee's groups returns nothing, and an intern can
  never retrieve a finance-only article, even by its exact title.
- **Retrieval eval in CI.** 100 golden questions: recall@5 1.000 and zero leaks on the first run
  (see [docs/build-log.md](docs/build-log.md) for why that number is optimistic).
- **The gatekeeper.** An MCP server (streamable HTTP, OAuth protected-resource metadata) where
  every tool call is checked against the employee's own token, a policy table, and an append-only
  audit log. Access requests wait for a manager and/or IT click; password resets wait for the
  employee's own confirmation. Approvals are never a tool the model can call.
- **29 attack scenarios, all blocked.** A scripted attacker tries data leaks, privilege
  escalation, prompt injection from a KB article and a ticket comment, approval forgery and
  token tampering. The suite is a CI gate, and a deliberate rule regression turns it red.

Next: the agent loop and live eval (phase 2), Keycloak, Zammad and Slack (phase 3), docs (phase 4).
