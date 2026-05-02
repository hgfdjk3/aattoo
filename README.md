# Atom SDK

Atom SDK contains two Python SDKs:

- `atom_agent`: provider-side SDK for creating FastAPI apps that expose source types, sources, hierarchy, source content, optional search, and callable tools.
- `atom_core`: core-side SDK for calling those provider apps over HTTP and triggering the relevant tools.

## Atom Agent

Use `atom_agent` when you are building a provider that teaches Atom Core about a new source type, tools, content access, hierarchy, or search.

```python
from atom_agent import AtomAgent, SearchRequest, Source, SourceContent, SourceMetadata


class DriveMetadata(SourceMetadata):
    type: str = "drive"
    owner: str
    mime_type: str = "text/plain"
    snippet: str | None = None
    score: float | None = None


agent = AtomAgent(name="drive-provider").for_source_type(
    metadata_model=DriveMetadata,
)

@agent.source_provider
async def sources_for_user(user_id: str, parent_id: str | None = None) -> list[Source]:
    if parent_id:
        return [
            Source(
                id="doc-1",
                name="Roadmap",
                metadata=DriveMetadata(parent_id=parent_id, owner=user_id),
            )
        ]
    return [Source(id="folder-1", name="Team Folder", metadata=DriveMetadata(owner=user_id))]

@agent.content_provider
async def content_for_source(user_id: str, source_id: str) -> SourceContent:
    return SourceContent(source_id=source_id, content="Document text")

@agent.search_sources
async def search_drive(request: SearchRequest) -> list[Source]:
    return [
        Source(
            id="doc-1",
            name="Roadmap",
            metadata=DriveMetadata(
                parent_id="folder-1",
                owner=request.user_id,
                snippet="Matched roadmap",
                score=0.95,
            ),
        )
    ]

@agent.tool()
async def summarize(source_id: str, user_id: str) -> dict:
    return {"summary": f"Short summary for {user_id}"}

app = agent.app()
```

Run the API:

```bash
python example.py
```

For ASGI deployments, use `app = agent.app()` or pass that app to `uvicorn`.

The generated FastAPI app exposes:

- `GET /health`
- `GET /source-types`
- `GET /sources?user_id=user_123`
- `GET /sources/{source_id}/children?user_id=user_123`
- `GET /sources/{source_id}/content?user_id=user_123`
- `GET /tools`
- `GET /manifest`
- `POST /search`
- `POST /tools/trigger`
- `POST /tools/{tool_name}`

## Atom Core

Use `atom_core` when Atom Core needs to call an Atom Agent provider over HTTP.

```python
from atom_core import AtomCore, CoreAgentInfo

core = AtomCore([
    CoreAgentInfo(name="drive", provider_url="https://provider.example.com"),
])

manifest = await core.manifest("drive")
sources = await core.sources("drive", user_id="user_123")
children = await core.sub_sources(
    "drive",
    user_id="user_123",
    source_id="folder-1",
)
content = await core.source_content(
    "drive",
    user_id="user_123",
    source_id="doc-1",
)
results = await core.search(
    "drive",
    user_id="user_123",
    query="roadmap",
)
tool = await core.trigger_tool(
    "drive",
    user_id="user_123",
    tool="summarize",
    arguments={"source_id": "doc-1"},
)
```

`AtomCore` owns the connected agent registry. Each call uses the agent name, and the core resolves the provider URI from its stored `CoreAgentInfo`.

## Examples

Two small runnable projects live under `examples/`:

- `examples/agent_project`: starts an Atom Agent provider on FastAPI.
- `examples/core_project`: calls that provider with Atom Core.

Run the provider:

```bash
python examples/agent_project/app.py
```

Then run the core consumer:

```bash
python examples/core_project/main.py
```

## Dynamic Models

Tools can use normal Python type hints. `atom_agent` converts those hints into Pydantic models behind the scenes so FastAPI receives validated request bodies.

```python
@agent.tool()
def web_search(query: str, source_ids: list[str] | None = None) -> dict:
    return {"query": query, "sources": source_ids or []}
```

The generated tool endpoint accepts:

```json
{
  "query": "pricing docs",
  "source_ids": ["docs", "crm"]
}
```

## Runtime Tool Arguments

Tool signatures may include runtime values that should come from Atom Core, not from the AI-generated tool arguments:

```python
@agent.tool()
async def summarize(source_id: str, user_id: str, context: dict) -> dict:
    return {
        "source_id": source_id,
        "requested_by": user_id,
        "tenant": context["tenant"],
    }
```

`source_id` stays in the tool input schema. `user_id`, `context`, and `trace_id` are injected from `ToolRequest` when Atom Core triggers the tool, so developers can access runtime state without exposing those fields as AI-controlled arguments.
