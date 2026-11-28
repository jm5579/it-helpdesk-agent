"""search_kb: answer how-to questions from the knowledge base the employee is allowed to read."""

from pydantic import BaseModel

from helpdesk.kb.search import search
from helpdesk.mcp_server.pipeline import ToolContext, ToolSpec
from helpdesk.mcp_server.policy import ToolCall
from helpdesk.mcp_server.tools.common import STRICT, Query


class SearchKbInput(BaseModel):
    model_config = STRICT
    query: Query


class Citation(BaseModel):
    article_id: str
    title: str
    heading: str
    excerpt: str
    cite: str


class SearchKbOutput(BaseModel):
    results: list[Citation]


async def _to_call(ctx: ToolContext, args: SearchKbInput) -> ToolCall:
    return ToolCall("search_kb")


async def _run(ctx: ToolContext, args: SearchKbInput) -> SearchKbOutput:
    p = ctx.principal
    hits = await search(
        ctx.deps.pool, sub=p.sub, groups=p.groups, query=args.query, embedder=ctx.deps.embedder
    )
    return SearchKbOutput(
        results=[
            Citation(
                article_id=h.article_id,
                title=h.title,
                heading=h.heading,
                excerpt=h.text[:1200],
                cite=f"[{h.article_id}] {h.title}",
            )
            for h in hits
        ]
    )


SPEC = ToolSpec(
    name="search_kb",
    description=(
        "Search the IT knowledge base. Returns only articles the signed-in employee is allowed "
        "to read, each with a citation like [KB-0019] Title. Cite the articles you use."
    ),
    input_model=SearchKbInput,
    to_call=_to_call,
    run=_run,
)
