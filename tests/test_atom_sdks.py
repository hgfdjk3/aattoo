from __future__ import annotations

import httpx
import pytest
from pydantic import BaseModel
from atom_agent import (
    AtomAgent,
    SearchRequest,
    Source,
    SourceMetadata,
    ToolRequest,
)
from atom_core import AtomCore, CoreAgentInfo


@pytest.mark.asyncio
async def test_agent_sdk_registers_tools_and_triggers_tools() -> None:
    agent = AtomAgent(name="demo")

    @agent.tool(description="Summarize a document")
    async def summarize(source_id: str, user_id: str) -> dict[str, str]:
        return {"summary": f"summary for {source_id}", "user_id": user_id}

    result = await agent.trigger_tool(
        ToolRequest(user_id="u1", tool="summarize", arguments={"source_id": "doc-1"})
    )

    assert result.status == "ok"
    assert result.result == {"summary": "summary for doc-1", "user_id": "u1"}
    assert agent.manifest().tools[0].name == "summarize"
    assert "user_id" not in agent.manifest().tools[0].input_schema["properties"]


@pytest.mark.asyncio
async def test_agent_sdk_injects_tool_runtime_context_only_when_requested() -> None:
    agent = AtomAgent(name="demo")

    @agent.tool()
    async def audit(source_id: str, user_id: str, context: dict, trace_id: str | None = None) -> dict:
        return {
            "source_id": source_id,
            "user_id": user_id,
            "role": context["role"],
            "trace_id": trace_id,
        }

    result = await agent.trigger_tool(
        ToolRequest(
            user_id="u1",
            tool="audit",
            arguments={"source_id": "doc-1"},
            context={"role": "admin"},
            trace_id="trace-1",
        )
    )

    assert result.status == "ok"
    assert result.result == {
        "source_id": "doc-1",
        "user_id": "u1",
        "role": "admin",
        "trace_id": "trace-1",
    }
    assert set(agent.manifest().tools[0].input_schema["properties"]) == {"source_id"}


def test_agent_sdk_builds_fastapi_app_from_agent() -> None:
    agent = AtomAgent(name="demo")
    app = agent.app()

    assert app.title == "demo Atom Agent"


def test_atom_agent_infers_source_type_from_metadata_model() -> None:
    class TicketMetadata(SourceMetadata):
        type: str = "ticket"
        status: str = "open"

    agent = AtomAgent(name="tickets").for_source_type(metadata_model=TicketMetadata)

    assert agent.manifest().source_types[0].id == "ticket"
    assert agent.manifest().source_types[0].capabilities == []


def test_agent_can_register_source_type_with_decorator_syntax() -> None:
    agent = AtomAgent(name="docs")

    @agent.source_type(description="Workspace docs")
    class DocsMetadata(SourceMetadata):
        type: str = "docs"
        owner: str

    assert DocsMetadata.model_fields["type"].default == "docs"
    assert agent.manifest().source_types[0].id == "docs"


@pytest.mark.asyncio
async def test_agent_sdk_exposes_source_types_and_hierarchy() -> None:
    class DriveMetadata(SourceMetadata, BaseModel):
        type: str = "drive"
        owner: str
        parent_id: str | None = None

    agent = AtomAgent(name="docs-provider")
    agent.source_type(DriveMetadata, id="drive", name="Drive", description="Workspace files")

    @agent.source_provider
    async def sources_for_user(user_id: str, parent_id: str | None = None) -> list[Source]:
        if parent_id == "folder-1":
            return [
                Source(
                    id="doc-1",
                    name="Roadmap",
                    metadata=DriveMetadata(parent_id="folder-1", owner=user_id),
                )
            ]
        return [Source(id="folder-1", name=f"{user_id} Folder", metadata=DriveMetadata(owner=user_id))]

    assert (await agent.available_sources("u1"))[0].id == "folder-1"
    child = (await agent.available_sources("u1", "folder-1"))[0]
    assert child.id == "doc-1"
    assert child.metadata.owner == "u1"
    assert child.metadata.parent_id == "folder-1"
    assert agent.manifest().source_types[0].capabilities == ["hierarchy", "sources"]


def test_agent_registers_tool_groups_and_attaches_tools() -> None:
    agent = AtomAgent(name="group-demo")
    drive_type = agent.source_type(id="drive", name="Drive")
    document_tools = agent.tool_group("document-tools", description="Tools for working with documents", source_types=drive_type)

    @agent.tool(groups=document_tools)
    def summarize(source_id: str) -> dict[str, str]:
        return {"source_id": source_id}

    manifest = agent.manifest()
    assert manifest.tool_groups[0].name == "document-tools"
    assert manifest.tool_groups[0].source_types == ["drive"]
    assert manifest.tool_groups[0].tools == ["summarize"]
    assert manifest.tools[0].groups == ["document-tools"]


@pytest.mark.asyncio
async def test_core_sdk_calls_agent_provider_over_http() -> None:
    class DriveMetadata(SourceMetadata, BaseModel):
        type: str = "drive"
        snippet: str | None = None
        score: float | None = None
        parent_id: str | None = None

    agent = AtomAgent(name="provider").for_source_type(DriveMetadata, id="drive", name="Drive")
    document_tools = agent.tool_group("document-tools", description="Document tools", source_types=agent.manifest().source_types[0])

    @agent.source_provider
    async def sources_for_user(user_id: str, parent_id: str | None = None) -> list[Source]:
        if parent_id == "folder-1":
            return [Source(id="doc-1", name="Roadmap", metadata=DriveMetadata(parent_id="folder-1"))]
        return [Source(id="folder-1", name="Team Folder", metadata=DriveMetadata())]

    @agent.search_sources
    async def search_drive(request: SearchRequest) -> list[Source]:
        return [
            Source(
                id="doc-1",
                name="Roadmap",
                metadata=DriveMetadata(parent_id="folder-1", snippet=f"Matched {request.query}"),
            )
        ]

    @agent.tool(groups=document_tools)
    def extract_title(source_id: str, user_id: str) -> dict[str, str]:
        return {"title": "Roadmap", "source_id": source_id, "user_id": user_id}

    app = agent.app()
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://provider") as client:
        core = AtomCore(client=client)
        core.connect_agent("drive", "http://provider")
        manifest = await core.manifest("drive")
        sources = await core.sources("drive", user_id="u1")
        source = await core.source("drive", user_id="u1", source_id="folder-1")
        children = await core.sources("drive", user_id="u1", parent_id="folder-1")
        results = await core.search("drive", user_id="u1", query="roadmap")
        tool = await core.trigger_tool(
            "drive",
            user_id="u1",
            tool="extract_title",
            arguments={"source_id": "doc-1"},
        )

    assert list(core.agents) == ["drive"]
    assert core.agent("drive").provider_url == "http://provider"
    assert core.agent("drive").manifest == manifest
    assert manifest["source_types"][0]["id"] == "drive"
    assert manifest["source_types"][0]["capabilities"] == ["hierarchy", "search", "sources"]
    assert manifest["tool_groups"][0]["name"] == "document-tools"
    assert manifest["tool_groups"][0]["tools"] == ["extract_title"]
    assert manifest["tools"][0]["groups"] == ["document-tools"]
    assert source["id"] == "folder-1"
    assert sources[0]["id"] == "folder-1"
    assert children[0]["id"] == "doc-1"
    assert results[0]["id"] == "doc-1"
    assert results[0]["metadata"]["snippet"] == "Matched roadmap"
    assert tool["result"] == {"title": "Roadmap", "source_id": "doc-1", "user_id": "u1"}


def test_core_tracks_connected_agents() -> None:
    core = AtomCore([{"name": "notes", "provider_url": "http://notes"}])
    drive = core.connect_agent("drive", "http://provider")

    assert core.agent("drive") is drive
    assert core.agent("notes").provider_url == "http://notes"
    assert core.agents["drive"].provider_url == "http://provider"

    with pytest.raises(ValueError):
        core.connect_agent("drive", "http://other")

    core.connect_agent("drive", "http://other", replace=True)
    assert core.agent("drive").provider_url == "http://other"

    core.disconnect_agent("drive")
    assert list(core.agents) == ["notes"]


def test_core_accepts_agent_info_objects() -> None:
    core = AtomCore([CoreAgentInfo(name="crm", provider_url="http://crm", metadata={"team": "sales"})])

    assert core.agent("crm").provider_url == "http://crm"
    assert core.agent("crm").metadata == {"team": "sales"}
