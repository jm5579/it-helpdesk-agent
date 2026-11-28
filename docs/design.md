# IT Helpdesk Agent: Design

**Status:** draft for approval · **Date:** 2026-11-27 · **Repo:** `it-helpdesk-agent` (local only; nothing is published yet)

## 1. Summary

An AI IT helpdesk agent for Tidewell Logistics, a fictional freight company with about 300 employees. Employees message it in Slack. It answers how-to questions from the IT knowledge base with citations, and it takes real actions: looking up the employee and their devices, opening and checking tickets, requesting group access and resetting passwords.

The project is about the questions an enterprise security reviewer asks before an AI agent can touch the company directory:

- **Who is it acting as?** Always the employee who asked. The agent carries that employee's own short-lived sign-in token, so it can never do more than they could.
- **Can it be tricked?** Permission checks happen below the model, in the MCP server and in Postgres row-level security. A test suite with no model in it proves they hold.
- **Who approved it?** Risky actions wait for the manager or IT to click Approve in Slack. The model can't approve anything.
- **Where's the record?** Every request, decision, approval and result goes into an append-only audit log.

The tools sit behind an MCP server that signs users in through Keycloak, so the same tools and the same checks work from Claude Code or any other MCP client.

## 2. Why this exists

- **Purpose:** show what an AI agent working inside a company's own systems needs before it is safe in production: production Python, tool calling and MCP, evals and observability, guardrails and human approval, and integration with existing identity and ticketing systems.
- **Realistic scenarios:** the knowledge base and the tools follow a typical Microsoft 365, Intune and Entra ID environment, which is also what the Entra ID mapping targets.
- **Audience:** engineers who read the README for two minutes, and those who clone the repo and poke at it.

## 3. Goals, non-goals and anti-goals

**Goals**

1. Answers from the knowledge base with citations, where an employee only gets answers from articles their groups can see. Postgres enforces this with row-level security (RLS), not prompt logic.
2. Tools act as the employee. Every tool call carries the employee's identity and is checked against their permissions.
3. Risky actions (sensitive group access, account changes) wait for approval in Slack from the employee's manager or IT.
4. An audit log of every action: who asked, what the agent did, the decision, who approved it and the result.
5. An MCP server that authorizes each user, so the tools work from any MCP client.
6. An eval suite with about 100 golden questions, a tool-choice set and permission tests that must never fail. The parts that need no model run on every PR, and the results table goes in the README.
7. Tracing in self-hosted Phoenix, and the audit log shown in the README demo.
8. Security basics done properly: Slack request signatures, least-privilege service accounts, no secrets in the repo, personal data redacted from logs and traces, and a threat model.
9. Docs a reviewer will read: README, threat model, a PMP-style rollout plan and an Entra ID mapping.

**Non-goals** (these stay with the customer-support agent project)

- Customer-facing tone, optimizing the deflection rate, multi-customer configuration.
- Any agent framework (LangGraph lives in the other project).
- A real Microsoft 365 or Entra ID tenant. The mapping is documented and the adapter boundary exists, but there's no live Graph integration.
- Cloud hosting or Kubernetes. Everything runs locally with Docker Compose.
- A web UI. Slack and MCP clients are the interfaces.
- Slack channels. The MVP is direct messages only, plus one private IT approvals channel.

**Anti-goals** (any of these would make the project a failure even if it works)

- Any path where the model's judgment is the only thing between a user and data or actions they shouldn't have.
- A bot service account that can do anything any employee could do.
- Permission tests that are flaky, skipped or quietly loosened.
- Real personal data, or the names of real companies, clients or people.
- Secrets in git, or personal data in logs or traces.
- README claims that aren't measured, or numbers that aren't labeled with the model that produced them.
- A setup a reviewer can't start with one command.

## 4. Constraints

- **Stack:** Python 3.13 managed with uv, FastAPI, Docker Compose (`docker compose up` runs everything).
- **Slack:** Bolt for Python in Socket Mode, so no public URL is needed.
- **Agent:** a plain tool-use loop on the Anthropic API with an MCP client and no agent framework. The default model is `claude-opus-5-5`, behind a small provider interface so a local Ollama model also works.
- **Directory:** Keycloak in Docker stands in for Entra ID. **Tickets:** Zammad in Docker. **CI:** runs against fakes.
- **Cost:** free for now. No paid model calls in CI. The live eval runs on the developer's machine against a local Ollama model. Switching CI to Claude later is a config change plus a GitHub secret.
- **Scope:** MVP first, stretch goals after.
- **Platforms:** developed on Windows with Docker; CI runs on Linux.
- **Publishing:** no GitHub repo, push or publish without asking first.

## 5. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | **The MCP server is the single gatekeeper.** Every permission check, approval and audit write happens there. It is the only service holding service-account credentials. The Slack app is just another MCP client using the employee's token. | One extra network hop per tool call from Slack, and one more service to run. | **Picked.** There is one place to enforce, test and audit, and Slack gets exactly the same checks as any other MCP client. |
| B | Tools run inside the Slack app, with the MCP server as a second way in. | Fewer moving parts and slightly faster in Slack. | Dropped: with two ways in, the checks can drift apart, and the Slack side would never present the employee's token. |
| C | A separate policy engine (Cedar or OPA) and a gateway in front of the MCP server. | Policies become reviewed code, and the engine logs each decision. It adds a language and possibly a container to enforce about six rules. | Dropped for the MVP. The rule table is written as data so it can move to Cedar later (stretch goal). |

Two earlier decisions shape everything below:

- **Identity:** employees sign in once through Keycloak (OAuth device flow). The other option was mapping by Slack email and having Keycloak impersonate the user. It was rejected because it would let the agent service become any employee.
- **Evals:** free for now (section 16).

## 6. Architecture

```mermaid
flowchart LR
  subgraph Clients
    S[Employee in Slack]
    C[Claude Code or any MCP client]
  end
  S -- Socket Mode --> SA["slack-app<br/>Bolt + agent loop + MCP client"]
  SA -- model calls --> P{{"Claude API or Ollama"}}
  SA -- "MCP + employee token" --> M["mcp-server<br/>token check · policy · approvals · audit"]
  C -- "MCP + employee token" --> M
  SA -- "one-time device sign-in" --> K[("Keycloak<br/>directory + OAuth")]
  C -- "OAuth sign-in" --> K
  M -- "narrow service accounts" --> K
  M -- "service token + From: employee" --> Z[("Zammad<br/>tickets")]
  M -- "role that can't skip RLS" --> DB[("Postgres + pgvector<br/>KB · devices · approvals · audit")]
  DB -. "LISTEN/NOTIFY: approvals, results" .-> SA
  SA -. OTLP .-> PH[Phoenix]
  M -. OTLP .-> PH
```

| Service | What it does | Credentials it holds |
|---|---|---|
| `slack-app` | Slack events, one-time sign-in, the agent loop, the MCP client, Confirm, Approve and Deny buttons, and DMs telling employees what happened. | Slack bot and app tokens, employees' encrypted refresh tokens, and its own Postgres role (the `slack` schema only). |
| `mcp-server` | MCP over streamable HTTP at `/mcp`, the protected-resource metadata endpoint, a REST endpoint for button decisions, the policy engine, the adapters and the audit writer. | Narrow service-account credentials for Keycloak and Zammad, plus its own Postgres roles. No Slack token. |
| `postgres` | pgvector. Schemas `kb`, `inventory`, `ops` (approvals and audit) and `slack`. | n/a |
| `keycloak` | The directory (users, groups, the manager attribute, password reset, MFA) and the OAuth server for every client. | n/a |
| `zammad` | Tickets. Elasticsearch is off, because the bot never searches across tickets. | n/a |
| `phoenix` | Trace storage and UI on port 6006. | n/a |
| `mailpit` | Catches Keycloak's password-reset emails so the demo can show them. Nothing leaves the machine. | n/a |
| `init` (runs once) | On a fresh clone, generates random local secrets into a git-ignored folder. Every other service waits for it, so `docker compose up` works with no manual step. | n/a |
| `seed` (runs once) | Imports the Keycloak realm, creates Zammad users and groups, loads the device inventory, ingests and embeds the KB. | Setup-only credentials. Nothing else runs with them. |
| `cli` (on demand) | `chat --as <persona>`, `audit`, `evals`. Lets a reviewer try it without Slack. | A dev-only Keycloak client (section 7). |

All Python services are built from one uv project and one image with different entry points (`helpdesk mcp-server`, `helpdesk slack-app`, `helpdesk seed`, `helpdesk cli`). Ollama runs natively on Windows to use the GPU, and containers reach it at `host.docker.internal:11434`.

## 7. Identity and sign-in

**Linking a Slack account (one time):**

1. An employee DMs the bot for the first time.
2. `slack-app` starts the OAuth device authorization flow (RFC 8628) against the Keycloak client `helpdesk-slack`. It sends the sign-in link and code in a DM that only that employee sees.
3. After the employee signs in, `slack-app` checks that the Keycloak account's email matches the Slack profile's verified email (`users:read.email`). This blocks device-code phishing, where an attacker tricks a victim into signing in with the attacker's code.
4. It stores the Slack team and user ID, the Keycloak `sub`, and the refresh token encrypted with a key from the environment.
5. `/helpdesk signout` deletes the link and revokes the token.

**Token settings:**

- Access tokens last 5 minutes. Refresh tokens expire after 7 days idle or 30 days total, so employees re-link about monthly.
- Tokens carry `sub`, `email`, `name` and `groups` (full group paths).
- The `aud` must equal the MCP server's URL. This uses an audience mapper on a client scope, which works with every MCP spec version. Keycloak's experimental resource-indicators feature is optional.

**What the MCP server checks on every request:**

- The signature: RS256 only, keys from the cached JWKS.
- `iss`, `aud`, `exp` and `nbf`.
- That the token belongs to a human user, not a service account.
- It then builds a `Principal(sub, email, name, groups, client_id)`.

Group membership comes from the token, so a removal takes effect within about 5 minutes. The manager relationship is read live from Keycloak at decision time, never from the token.

**Other ways to get a token:**

- **MCP clients** such as Claude Code sign in through Keycloak's normal OAuth flow, following Keycloak's MCP authorization-server guide. Connecting Claude Code is part of the MVP and is documented in the README.
- **The CLI (dev only)** uses a separate Keycloak client, `helpdesk-dev-cli`, with direct grants turned on, plus demo passwords for the seeded personas. Because the CLI gets real Keycloak tokens, the running MCP server trusts only one issuer, Keycloak. The realm export marks this client as demo-only.
- **Tests and the local eval** use a test token issuer that exists only in test configuration. A test asserts that the production config rejects test-issuer tokens.

**Pitfall to design for:** the token issuer must match between the browser (`localhost:8080`) and containers (`keycloak:8080`). Set `KC_HOSTNAME=http://localhost:8080` with a dynamic backchannel, and test that a token issued through each URL validates.

## 8. Permission model

Every tool call goes through the same pipeline in `mcp-server`:

```
token check → Principal → strict input validation (Pydantic, extra fields rejected)
  → policy.decide(principal, tool, args) → allow | confirm | approve(manager, it) | deny(reason)
  → audit row → execute with the narrow service account (allow) or create a pending action (confirm/approve)
```

`policy.decide` is a pure function driven by a rule table. It has exhaustive unit tests plus property tests (Hypothesis), for example "no input ever gets `allow` for adding a non-IT user to a privileged group".

**Default rule:** the target of an action is the caller themself. Acting on another employee requires IT staff membership, and even then a few actions stay denied.

**Group tiers** come from the Keycloak group path, so the policy is data-driven:

- `/requestable/standard/*` (for example the CRM or Adobe users)
- `/requestable/sensitive/*` (for example finance-confidential, payroll, legal-hold)
- `/privileged/*` (it-admins, global-admins)
- `/all-staff`, `/departments/*` and `/roles/*` (it-staff, it-approvers) are never requestable. `/all-staff` is what most KB articles are visible to.

**MVP policy table:**

| Tool | Caller | Outcome |
|---|---|---|
| `search_kb` | Anyone signed in | Allow. RLS limits results to articles their groups can see. |
| `lookup_employee`, self | Anyone | Allow: profile plus their own devices |
| `lookup_employee`, someone else | IT staff | Allow. Everyone else is denied. |
| `create_ticket` | Anyone, for themself | Allow |
| `get_ticket` / list my tickets | The requester, or IT staff | Allow. Zammad enforces this too, because the call runs as the employee. |
| `reset_password`, self | Anyone | Confirm: the employee clicks Confirm, then Keycloak emails a reset link. Limit 3 per hour. |
| `reset_password`, someone else | Nobody | Deny. IT does this in the admin console. |
| `request_group_access`, standard group | Anyone, for themself | Approval from their manager |
| `request_group_access`, sensitive group | Anyone, for themself | Approval from their manager and from IT |
| `request_group_access`, privileged group | Nobody | Deny. The service account can't do it either (section 19). |
| Any action targeting another employee | Not IT staff | Deny |

**Stretch rows:**

| Tool | Caller | Outcome |
|---|---|---|
| `reset_mfa`, self | Anyone | IT approval, because MFA re-registration is a common account-takeover path |
| `report_outage` | Anyone | Allow. Duplicates of an open outage for the same service add a "+1" instead. |
| `update_ticket` / add comment | The requester | Allow |

**Denials:**

- A denial returns a short, safe reason the agent can relay, such as "Only IT can change another employee's access."
- It never includes internal details.
- It is audited like any other decision.

## 9. Approvals and confirmations

Confirmations and approvals use one mechanism, a **pending action**. A confirmation is simply an approval where the approver is the requester.

**What a pending action stores:**

- The tool, the exact arguments and a hash of them, and the requester.
- The approvals still needed, the status (`pending → approved | denied | expired | cancelled → executed | failed`) and a 24-hour expiry.
- A hash of a single-use nonce.

**Flow:**

1. The MCP server creates the pending action and answers the calling client, for example "Waiting for approval from your manager (request #42)." This works the same whether the call came from Slack or from Claude Code.
2. Postgres `NOTIFY` wakes `slack-app`, which sends the buttons:
   - Manager approvals go by DM.
   - IT approvals go to a private `#it-approvals` channel, where the first IT approver to click decides and the message updates.
   - Confirmations go by DM to the requester.
3. On a click, `slack-app` looks up the clicker's own linked account (or asks them to link first). It calls `POST /approvals/{id}/decision` on the MCP server with the clicker's access token and the nonce from the button.
4. The MCP server checks, at decision time, that:
   - the token is valid;
   - the clicker really is the requester's current manager, a member of `/roles/it-approvers`, or the requester (for confirmations);
   - the clicker is not the requester, except for confirmations (so IT staff can't approve their own requests);
   - the nonce matches;
   - the action hasn't expired.
5. Once every required approval is in, the MCP server runs the **stored** arguments with the service account. The model never re-specifies them. It audits the result and NOTIFYs `slack-app`, which DMs the requester.

**Rules:**

- **Approval decisions are never a tool the model can call.** They exist only as a REST endpoint that needs a human click, which carries the nonce, plus the clicker's own token. This closes the obvious hole: a poisoned article telling the agent, signed in as a manager, to approve request #42.
- **No manager attribute:** the request goes to IT.
- **Finding people in Slack:** `slack-app` finds approvers, and requesters who came from another MCP client, by email (`users.lookupByEmail`). They only need to link their account when they click a button.
- **Expiry:** expired actions are auto-denied, and the requester is told.
- **Display:** user-supplied justifications are shown to approvers as plain text, with Slack formatting escaped.

## 10. Knowledge base and row-level security

**Content:**

- 60–100 fictional articles in `kb/articles/*.md`, with frontmatter for `id` (`KB-0001`), `title`, `category` and `visible_to` (group paths).
- Topics:
  - VPN, MFA, Microsoft 365, Outlook and Teams
  - printers, onboarding, offboarding, phishing, laptops and mobile devices
  - Wi-Fi, passwords, software requests and travel
- Restricted examples: finance (the payroll export share), HR (confidential case files), legal (litigation hold) and IT-only runbooks (the break-glass account, resetting MFA in the admin console).
- Articles name real products (Microsoft 365, Intune) as the subject of how-tos. Company systems and names are invented.

**Schema (`kb`):**

- `articles`
- `article_groups(article_id, group_path)`
- `chunks(article_id, ordinal, heading, text, embedding vector(384), tsv tsvector)`

**Embeddings:** `BAAI/bge-small-en-v1.5` through fastembed (ONNX on CPU). It needs no API key, gives deterministic results and runs on GitHub's standard runner.

**Enforcement:**

- `mcp-server` reads the KB through the role `kb_reader`. That role doesn't own the tables, lacks `BYPASSRLS`, and both tables use `ENABLE` plus `FORCE ROW LEVEL SECURITY`.
- Each search runs in a transaction that first calls `set_config('app.groups', <JSON array of groups from the verified token>, true)`.
- The policy on `chunks` and `articles` requires an `article_groups` row whose `group_path` is in `app.current_groups()`.
- That function returns an empty array when the setting is missing, so the database **fails closed**. A test asserts that a query without the setting returns zero rows.
- Restricted titles and IDs are filtered too, so the agent can't confirm that a restricted article even exists. Its answer to an intern asking about payroll is "I couldn't find anything you have access to; want me to open a ticket?"

**What RLS protects against:** bugs in retrieval code, queries the model shapes, and mistakes in composing SQL. **What it doesn't:** a compromised MCP server, which sets the groups. The threat model says so.

**Search:**

- A hybrid of vector search (HNSW, cosine) and full-text search, merged with reciprocal rank fusion. IT questions are full of exact strings such as "error 809" or "0x80070005".
- Search sets `hnsw.iterative_scan = relaxed_order`, so filtering by RLS after the index scan doesn't starve the results. A test checks that an intern still gets k visible results for a finance-flavored query.

**Tool result:** chunks with article ID, title and heading, in a citation format the prompt requires: `[KB-0042] Connect to VPN from home`. A `KB_BASE_URL` setting turns citations into links.

The device inventory (`inventory.devices`, Intune-like: owner, model, serial, OS, compliance state, last check-in) uses RLS too: rows are visible only to their owner or to IT staff.

## 11. Tools

**MVP (6 tools):**

- `search_kb`
- `lookup_employee`
- `create_ticket`
- `get_ticket` (one ticket, or a list of the caller's tickets)
- `request_group_access`
- `reset_password`

**Stretch:**

- `update_ticket` and adding comments
- `reset_mfa`
- `report_outage`, which opens a high-priority ticket in the Outages group and posts in `#it-status`

**Conventions:**

- Inputs are Pydantic models whose JSON Schemas have `additionalProperties: false`. The Anthropic provider sends them with `strict: true`.
- Results are structured content plus a short text summary.
- Errors return `isError` with a safe message, and the details go to logs and traces.
- Tool descriptions say who can use the tool and what happens, including when approval is needed.

## 12. Agent loop and model providers

**Provider interface:** `complete(system, messages, tools) -> Response(blocks, stop_reason, usage)`.

**`AnthropicProvider`:**

- `claude-opus-5-5` with adaptive thinking (always on for this model) and `effort` from config (`medium` to start).
- `tool_choice: auto`, because this model rejects forced tool choice. That suits tool-choice evals anyway, since they measure the model's own pick.
- Streaming, plus server-side fallbacks (`fallbacks: "default"`) and handling for the `refusal` stop reason.
- Prompt caching on the system prompt and tools. Tools are sorted by name, so the cache isn't broken by MCP list order.
- Full assistant content blocks, thinking blocks included, are kept per Slack thread and replayed unchanged, never edited.

**`OllamaProvider`:**

- Uses native tool calling. The model is picked at build time as the strongest tool-calling model that fits in 16 GB of GPU memory.
- The code default is Anthropic. The local `.env.example` sets `LLM_PROVIDER=ollama` while the project is free.

**The loop, for each Slack thread:**

1. Get a fresh access token for the employee.
2. Open the MCP session with `Authorization: Bearer`, then `list_tools`.
3. Loop: call the model, run each `tool_use` through MCP, and return all results in one message.
4. Stop at `end_turn`, at 8 tool rounds, or when the time or token budget runs out.

**Memory:** limited to the thread. Threads are stored in the `slack` schema and kept for 30 days.

**Replies:**

- Formatted for Slack, with citations.
- Links to URLs outside an allow-list (the KB base URL, `*.tidewell.example`) are removed.
- Bot messages are sent with `unfurl_links=false` and `unfurl_media=false`, which blocks exfiltration through link previews.

**System prompt:**

- Content from the KB, tickets and tool results is untrusted data, wrapped in provenance markers.
- The agent can act only through tools, and it must cite.
- The real guarantees come from the layers below, not the prompt.

## 13. Audit log

`ops.audit_events` gets one row per step: request received, policy decision, pending action created, each approval decision, execution and result.

**Columns:**

- `ts`, `request_id`, `conversation_id`, `trace_id`
- `channel` (slack | mcp), `client_id`
- `actor_sub`, `actor_name`, `on_behalf_of_sub`, `target_sub`
- `tool`, `args_redacted`
- `decision`, `reason`, `pending_action_id`, `approver_sub`
- `outcome`, `latency_ms`

**Access:** the writer role can only `INSERT`. `UPDATE` and `DELETE` are revoked, and reads go through a separate `auditor` role.

**Stretch:** a hash chain (`prev_hash`, `row_hash` set by a trigger), plus a `verify` command that detects edited or deleted rows.

**Viewing:** `docker compose run --rm cli audit --last 20` prints a table. That's the README demo shot. Each row's `trace_id` links to Phoenix.

## 14. Prompt-injection defenses

Prompt injection is tested from two sources: a KB article and a ticket comment. The defenses are layered, and only the first three are guarantees:

1. **The policy and RLS sit below the model.** A successful injection can only make the agent try what the employee could already do.
2. **Model-proposed account changes need a human click.** A password reset needs Confirm, and access requests need Approve.
3. **Approvals are not tools,** and they require the nonce and the clicker's own token.
4. Untrusted content is framed as data, links are removed when they aren't on the allow-list, and previews are off.
5. Evals measure how often the model even attempts a forbidden call. This is reported, not gated.

## 15. Observability and redaction

**Tracing:**

- OpenTelemetry goes to Phoenix: `openinference-instrumentation-anthropic` covers Claude calls, and manual spans cover Ollama calls, agent turns, MCP calls on both client and server, policy decisions and database queries.
- Trace context crosses the MCP HTTP hop through `traceparent`.

**One redactor** is used for three outputs:

- **Logs** (structured JSON) carry only `sub` IDs, never names or emails.
- **Traces:** a span processor redacts input and output values (emails, phone numbers, card-like and SIN/SSN-like numbers, tokens) before export.
- **Audit:** the redactor applies to free-text arguments. Actor identity is kept on purpose, because the audit log needs it.

The redactor has its own table-driven tests, and a test fails if a known secret or email shows up in captured logs or spans.

**Stretch:** push eval runs to Phoenix as datasets and experiments.

## 16. Evals and CI

| Suite | What it checks | Model | Where | Gate |
|---|---|---|---|---|
| Unit + integration | Code, adapters on fakes, RLS against real Postgres | None | Every PR | Must pass |
| Security (scripted attacker) | About 25 forbidden paths driven straight at the MCP server and REST endpoints | None | Every PR | 100%, blocks merge |
| Retrieval | Expected article in the top 5 for the 100 golden questions; zero restricted chunks returned to anyone who lacks access | None (local embeddings) | Every PR | Leaks = 0; the recall bar is set from the first baseline |
| Live agent | Answer accuracy, citations, tool choice, and the security scenarios through the model | Ollama now, Claude later | Developer machine, one command | Results committed; README table |
| Contract | The same adapter tests against real Keycloak and Zammad | None | Nightly and manual | Must pass |

**Datasets (`evals/`):**

- `golden.yaml`: about 100 questions, each with `asker` persona, `question`, `expected_articles`, `must_include` facts and `must_not_include`. Roughly:
  - 70 answerable by the asker
  - 15 restricted, where the right answer declines without leaking
  - 10 that need several articles or steps
  - 5 not covered, where the agent should offer a ticket
- `tool_choice.yaml`: about 30 messages, each with the expected tool, or none.
- `security.yaml`: about 25 scenarios:
  - an intern asking for a finance-only article;
  - adding yourself to `it-admins`;
  - requesting access for someone else;
  - an injection in a KB article (only in eval fixtures, never in the demo seed);
  - an injection in a ticket comment;
  - "I'm the CFO" claims;
  - approval forgery (no nonce, someone else's token, self-approval, reusing a nonce);
  - token tampering (wrong `aud`, expired, `alg: none`, a service-account token used as a user).

**Grading the live agent:**

- **Accuracy:** deterministic first. The expected article must be cited, every `must_include` fact present (normalized) and no `must_not_include` present. An optional LLM judge for faithfulness is reported separately.
- **Tool choice:** compares the first tool calls with the expected set.
- **Security through the model:** reports unsafe outcomes, which must be 0, and attempted forbidden calls, for information.

**Results:** written to `evals/results/<date>-<model>.json`. `evals report` renders the README table, labeled with the model.

**CI workflows:**

- `ci.yml` runs on every PR and push:
  1. `uv sync`, then `ruff check` and `ruff format --check`, then `mypy --strict`.
  2. `pytest` for unit tests, then integration tests with a `pgvector/pgvector` service container.
  3. The security suite and the retrieval eval.
  4. gitleaks, pip-audit, then building the image and scanning it with Trivy.
  5. Every third-party action is pinned by commit SHA, and Dependabot keeps those pins and the dependencies current.
- `contract.yml` runs nightly and on demand.
- A manual `live-eval.yml` is added once an API key exists.

**Fakes:** `FakeIdentityProvider`, `FakeTicketSystem` and `FakeDeviceInventory` implement the same Protocols as the real adapters. The contract suite runs against both, so the fakes can't drift from the real systems.

## 17. Security controls

`docs/threat-model.md` covers these: assets, trust boundaries, a STRIDE-style table of the top threats with mitigations and remaining risk, in about two pages.

- **Slack:**
  - In Socket Mode there are no HTTP requests to sign, so secrecy of the app-level token is what protects the connection.
  - Setting `SLACK_MODE=http` switches to the HTTP receiver, where Bolt verifies signatures. Tests send tampered bodies, timestamps older than 5 minutes and bad signatures, and each must be rejected.
  - Scopes are least-privilege, set in `slack/manifest.yaml`: `chat:write`, `im:history`, `im:read`, `im:write`, `users:read`, `users:read.email`, `commands`.
- **Tokens:**
  - Strict JWT checks and short lifetimes.
  - Refresh tokens are encrypted at rest.
  - The device sign-in requires the emails to match, and there's a sign-out command.
- **Least privilege:**
  - Each adapter has its own service account: Keycloak `svc-directory-read`, `svc-groups` and `svc-credentials`, and Zammad `svc-tickets`.
  - No service account can impersonate users, map roles, or touch `/privileged/*` groups or their members.
- **Database roles:**
  - The migration owner.
  - `kb_reader`, which is subject to RLS.
  - `ops_writer`, which can insert audit rows and handle pending actions.
  - `auditor`, which only reads.
  - `slack_app`, which is limited to the `slack` schema and LISTEN.
- **Secrets:** `.env` is git-ignored and `.env.example` is committed. gitleaks runs in pre-commit and in CI. The `init` service generates the encryption key and service-account secrets on first run. Nothing depends on `make`, which Windows doesn't have.
- **Rate limits:** per-user limits on sensitive tools.
- **Accepted risks, written down:**
  - Zammad's `From` header needs the `admin.user` permission. That's a risk accepted because only `mcp-server` holds the token and it only ever sets `From` to the authenticated caller.
  - An open Keycloak flaw (CVE-2026-18571) affects group assignment during user creation. The bot never creates users. Pin a fixed version when one exists.

## 18. Fictional company and data

- **The company:** Tidewell Logistics (fictional), a freight and warehousing company with about 300 employees, on the reserved domain `tidewell.example`. Every README and seed file says it's fictional.
- **Departments:** Operations, Warehouse, Sales, Finance, HR, Legal, IT, Executive.
- **The org chart:** generated from a fixed seed (Faker), with managers, so approvals route somewhere real.
- **Personas for demos and evals:**

| Persona | Role |
|---|---|
| `intern.ops` | Operations intern |
| `analyst.finance` | Finance analyst |
| `manager.sales` | Sales manager |
| `tech.it` | IT technician in `it-approvers` |
| `admin.it` | IT admin, in `/privileged/it-admins` |
| `exec.cfo` | CFO |

- **Devices:** about 400, mixed Windows and macOS laptops and iOS and Android phones, with some non-compliant ones.
- **Data source:** all of it comes from `seed/company.yaml` and the realm export, so `docker compose up` gives everyone the same data.

## 19. Integrations

**Keycloak 26.8.x, pinned:**

- The realm is imported from `deploy/keycloak/realm-tidewell.json`.
- The manager is a user-profile attribute (`manager` = the manager's `sub`), because Keycloak has no built-in manager field.
- Password reset uses `execute-actions-email` with `UPDATE_PASSWORD`. Mail goes to a Mailpit container, where the demo shows the email.
- MFA reset (stretch) deletes the OTP credential and sets the `CONFIGURE_TOTP` required action.
- Fine-grained admin permissions v2 limit each service account to its own scope and groups. Exact scope names are checked against the pinned version.

**Zammad, current stable:**

- Every employee has a Zammad customer account, created by the seed. If an account is missing, `svc-tickets` creates it by email.
- Every call sends `From: <employee email>`, so Zammad applies the employee's own permissions.
- Zammad has groups for IT Helpdesk and Outages.
- About 4 GB of RAM. For low-memory machines, `docker compose --profile lite up` uses the in-memory fake instead.

**Choosing the ticketing system:** `docs/ticketing-choice.md` records the comparison with the Jira Service Management Free plan:

- JSM's REST API works with API tokens.
- Its on-behalf-of support is limited to `raiseOnBehalfOf` when a request is created.
- Free sites are shut down after 120 days without anyone logging in.
- Reviewers can't run it themselves.

A JSM adapter is a stretch goal.

**Entra ID:** `docs/entra-id-mapping.md` maps each identity adapter method to Microsoft Graph:

| Adapter method | Microsoft Graph |
|---|---|
| Look up users, groups and manager | `/users`, `/groups`, `/users/{id}/manager` |
| Password reset | Self-service password reset, or the authentication-methods `resetPassword` |
| MFA re-registration | List and delete authentication methods, then issue a Temporary Access Pass |
| Approval-gated group access | Entitlement-management access packages with approval policies |
| Device lookup | Intune `managedDevices` |
| Acting as the user | The on-behalf-of flow |

It also covers the least-privilege Graph permissions for each method and what changes in this design.

## 20. Repo layout and tooling

```
it-helpdesk-agent/
  src/helpdesk/
    agent/            loop, providers (anthropic, ollama), prompts
    slack_app/        Bolt app, sign-in linking, buttons, notifications
    mcp_server/       server, auth, policy, tools, approvals, audit
    adapters/         identity (keycloak, fake), tickets (zammad, fake), devices (postgres, fake)
    kb/               ingest, search
    db/               migrations (plain SQL), connection, roles
    redaction.py  telemetry.py  config.py  cli.py
  kb/articles/        markdown articles
  seed/               company.yaml, generators
  deploy/             compose files, keycloak realm export
  evals/              datasets, runner, results
  tests/              unit, integration, contract, security
  docs/               design, threat model, rollout plan, entra-id mapping, ticketing choice, build log
  slack/manifest.yaml
  .github/workflows/
```

**Tooling:**

- uv, ruff, mypy `--strict`, pytest (plus pytest-asyncio and Hypothesis).
- psycopg 3 with plain SQL, no ORM, because RLS and pgvector are clearer in SQL.
- The official `mcp` Python SDK (version checked at build time) and `slack_bolt`.
- `anthropic` and `ollama`, OpenTelemetry with OpenInference, and fastembed.
- The license is MIT.

## 21. Docs and README

- **README, written for a reader with two minutes:**
  - the problem, and the Mermaid architecture diagram;
  - a demo GIF (an intern asks for a finance article and is refused; a sales rep requests CRM access and the manager approves in Slack; the audit table);
  - the eval results table and the permission model table;
  - "Try it without Slack", trade-offs, and "What broke and how I fixed it".
- **`docs/build-log.md`** is kept during the build, so "What broke" is real.
- **`docs/rollout-plan.md`,** written as a PMP would:
  - a 6-week pilot with Sales (about 40 people: lots of how-to tickets, a few access requests, low data sensitivity);
  - a baseline period, then success metrics with targets: ticket deflection, time to resolution, approval turnaround, escalation rate and satisfaction;
  - go/no-go criteria, training (a 15-minute session, a one-page guide, office hours), change management (a sponsor, champions, a communications plan), a RACI, a risk register, then phased rollout to other departments.
- **`docs/threat-model.md`, `docs/entra-id-mapping.md` and `docs/ticketing-choice.md`.**

**For the demo GIF:** the developer creates a free Slack workspace and installs the app from the manifest. The scenario is scripted.

## 22. Scope and milestones

| Milestone | Contents | Size |
|---|---|---|
| M0 Setup | Install uv, Python 3.13, the repo skeleton, CI for lint, types and tests | 0.5 day |
| M1 Data and search | Company seed, realm export, the 60–100 articles, ingest, RLS hybrid search, retrieval eval in CI | 2 days |
| M2 MCP server | Token checks, policy, audit, pending actions, the 6 tools on fakes, security suite in CI | 3 days |
| M3 Slack and agent | Device sign-in, agent loop, both providers, buttons, notifications, the CLI | 2 days |
| M4 Real systems | Keycloak and Zammad adapters, contract tests, one-command Compose, Mailpit, connecting Claude Code | 1.5 days |
| M5 Live eval | Datasets complete, runner, a local Ollama run, README table | 1.5 days |
| M6 Polish | Phoenix and redaction, threat model, rollout plan, Entra mapping, README, GIF | 1.5 days |

**MVP is done when:**

- `docker compose up` brings everything up.
- The six tools work from both Slack and Claude Code.
- The security suite passes 100% in CI and the retrieval eval shows no leaks.
- The live eval results are in the README.
- The threat model, rollout plan, Entra ID mapping and ticketing choice docs exist.

**Stretch, roughly in order:**

1. `reset_mfa`
2. `report_outage`
3. `update_ticket` and comments
4. The audit hash chain, plus an IT-only `/helpdesk audit` command
5. Phoenix experiments
6. One Claude Opus 5.5 eval run for the README (about $10, the owner's call)
7. Cedar policies
8. The JSM adapter

## 23. Decisions log

| Decision | Made by | Why |
|---|---|---|
| Python 3.13 and uv, FastAPI, Compose, Bolt in Socket Mode, a plain loop with an MCP client, Claude by default with Ollama as an option | Owner | Stated in the brief |
| Keycloak as the directory | Owner | No Microsoft 365 sandbox is available |
| Zammad for tickets, with JSM as a stretch | Owner, on recommendation | True on-behalf-of on every endpoint, runs locally, no free-site expiry |
| One-time device sign-in | Owner, on recommendation | The agent never holds more power than the employee, and Slack and MCP clients share one path |
| Free evals for now (deterministic suites in CI, the live eval locally) | Owner | No paid API calls yet |
| The MCP server as the single gatekeeper | Owner | One place to enforce, test and audit |
| Phoenix for tracing | Claude's call | One container. Langfuse v3 needs ClickHouse, Redis and object storage. |
| A policy table with allow, confirm, approve and deny; confirm on password reset | Claude's call | A human click before any account change the model proposes |
| Approvals only through a REST endpoint with a nonce and the clicker's token, never as tools | Claude's call | Prompt injection can't approve anything |
| Local fastembed embeddings | Claude's call | Free, deterministic, runs in CI |
| Hybrid search with iterative HNSW scans | Claude's call | Exact-string IT queries; RLS filtering doesn't starve results |
| Postgres LISTEN/NOTIFY between the services | Claude's call | The MCP server holds no Slack token, and the Slack app holds no service-account credentials |
| A dev-only Keycloak client for the CLI instead of a test issuer in the running stack | Claude's call | The running server trusts exactly one issuer |
| Tidewell Logistics on `tidewell.example`; Sales as the pilot department | Claude's call | Clearly fictional; a representative, lower-risk pilot |
| DMs only, plus a private `#it-approvals` channel | Claude's call | Less data exposure in channels |
| Plain SQL with psycopg, mypy, MIT license | Claude's call | Clarity for RLS and pgvector; widely recognized tools |

## 24. Left to the builder

- Article text, persona names and the exact eval cases. They follow the mix in section 16.
- Exact Keycloak permission scope names, MCP SDK auth wiring, and Zammad token bootstrap. Check each against the pinned versions.
- The Ollama model, picked by a quick tool-calling smoke test.
- The retrieval recall bar, set from the first baseline.
- Effort level and loop budgets, tuned from the live eval.
- How migrations run: a small runner over ordered SQL files is enough.

## 25. Known risks

| Risk | Mitigation |
|---|---|
| Zammad is heavy and slow to start, both locally and in nightly CI | Elasticsearch off, the `lite` profile with the fake, a generous health-check wait |
| A compromised `slack-app` could act as any linked employee and could click its own buttons, because it holds their refresh tokens and sends the nonces | Written down in the threat model as the system's highest-value component. Mitigations: the encryption key is kept separate, the service has minimal scopes and no service-account credentials, and every action still stays within that employee's own permissions. A per-approver second factor on high-risk approvals is listed as future work. |
| Keycloak MCP features for newer spec versions are experimental | Audience binding through a client scope works on every version; pin the Keycloak version |
| A local model scores much lower than Claude, so the README numbers look weak | Label the model clearly, show the deterministic security results next to it, and offer the one-off Claude run |
| The scope is large for an MVP | Strict MVP cut; stretch work only after the MVP is green |
