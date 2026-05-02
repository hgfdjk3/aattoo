from __future__ import annotations

import inspect
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from atom_agent.agent import AtomAgent
from atom_agent.models import SearchRequest, ToolRequest


def create_app(agent: AtomAgent, *, title: str | None = None) -> FastAPI:
    app = FastAPI(title=title or f"{agent.name} Atom Agent")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "agent": agent.name}

    @app.get("/source-types")
    async def source_types() -> list[dict[str, Any]]:
        return [source_type.model_dump() for source_type in agent.source_types]

    @app.get("/sources")
    async def sources(
        user_id: str | None = None,
        parent_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return [source.model_dump() for source in await agent.available_sources(user_id, parent_id)]

    @app.get("/sources/{source_id}/children")
    async def source_children(source_id: str, user_id: str | None = None) -> list[dict[str, Any]]:
        return [source.model_dump() for source in await agent.available_sources(user_id, source_id)]

    @app.get("/sources/{source_id}/content")
    async def source_content(source_id: str, user_id: str) -> dict[str, Any]:
        try:
            content = await agent.source_content(user_id, source_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return content.model_dump()

    @app.get("/tools")
    async def tools() -> list[dict[str, Any]]:
        return [tool.spec() for tool in agent.tools]

    @app.get("/manifest")
    async def manifest() -> dict[str, Any]:
        return agent.manifest().model_dump()

    @app.post("/search")
    async def search(request: SearchRequest) -> list[dict[str, Any]]:
        try:
            results = await agent.search(request)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return [result.model_dump() for result in results]

    @app.post("/tools/trigger")
    async def trigger_tool(request: ToolRequest) -> dict[str, Any]:
        result = await agent.trigger_tool(request)
        return result.model_dump()

    for tool in agent.tools:
        _register_tool_route(app, agent, tool.name, tool.input_model)

    return app


def _register_tool_route(
    app: FastAPI,
    agent: AtomAgent,
    tool_name: str,
    input_model: type[Any],
) -> None:
    async def tool_endpoint(payload: input_model) -> dict[str, Any]:  # type: ignore[valid-type]
        try:
            result = await agent.run_tool(tool_name, payload.model_dump())
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        if result.status == "error":
            raise HTTPException(status_code=400, detail=result.error)
        return result.model_dump()

    tool_endpoint.__name__ = f"{tool_name}_tool"
    tool_endpoint.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
        parameters=[
            inspect.Parameter(
                "payload",
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                annotation=input_model,
            )
        ],
        return_annotation=dict[str, Any],
    )
    app.post(f"/tools/{tool_name}", name=f"run_{tool_name}")(tool_endpoint)
