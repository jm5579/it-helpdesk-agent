# IT Helpdesk Agent

An AI IT helpdesk agent for Tidewell Logistics, a **fictional** 300-person company. Employees ask it
questions in Slack; it answers from a permissioned knowledge base and takes real actions as the
employee who asked — with approvals in Slack for risky changes and an append-only audit log of every
step. Its tools sit behind an MCP server that authorizes each user, so they work from any MCP client.

**Status: work in progress.** The design is in [docs/design.md](docs/design.md).
