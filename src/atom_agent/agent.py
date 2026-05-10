from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel

from atom_agent.models import (
    Manifest,
    SearchRequest,
    Source,
    SourceMetadata,
    SourceType,
    ToolRequest,
    ToolResult,
    ToolGroup,
    ToolSpec,
)
from atom_agent.tool import Tool

SourceProvider = Callable[[str, str | None], list[Source] | Awaitable[list[Source]]]
SearchProvider = Callable[[SearchRequest], list[Source] | Awaitable[list[Source]]]


class AtomAgent:
    def __init__(
        self,
        *,
        name: str,
    ) -> None:
        self.name = name
        self._tools: dict[str, Tool] = {}
        self._sources: dict[str, Source] = {}
        self._source_types: dict[str, SourceType] = {}
        self._tool_groups: dict[str, ToolGroup] = {}
        self._source_provider: SourceProvider | None = None
        self._search_provider: SearchProvider | None = None

    @property
    def tools(self) -> list[Tool]:
        return list(self._tools.values())

    @property
    def sources(self) -> list[Source]:
        return list(self._sources.values())

    @property
    def source_types(self) -> list[SourceType]:
        return list(self._source_types.values())

    @property
    def tool_groups(self) -> list[ToolGroup]:
        return list(self._tool_groups.values())

    def tool(
        self,
        func: Callable[..., Any] | Callable[..., Awaitable[Any]] | None = None,
        *,
        name: str | None = None,
        description: str | None = None,
        groups: ToolGroup | str | list[ToolGroup | str] | None = None,
    ) -> Callable[..., Any] | Tool:
        group_names = _group_names(groups)

        def decorator(inner: Callable[..., Any] | Callable[..., Awaitable[Any]]) -> Tool:
            registered = Tool(inner, name=name, description=description, groups=group_names)
            self.add_tool(registered)
            self._attach_tool_groups(registered.name, group_names)
            return registered

        if func is None:
            return decorator
        return decorator(func)

    def add_tool(self, tool: Tool) -> Tool:
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered.")
        self._tools[tool.name] = tool
        return tool

    def add_source(self, source: Source) -> Source:
        if source.id in self._sources:
            raise ValueError(f"Source '{source.id}' is already registered.")
        self._sources[source.id] = source
        return source

    def add_source_type(self, source_type: SourceType) -> SourceType:
        if source_type.id in self._source_types:
            raise ValueError(f"Source type '{source_type.id}' is already registered.")
        self._source_types[source_type.id] = source_type
        return source_type

    def add_tool_group(self, group: ToolGroup) -> ToolGroup:
        if group.name in self._tool_groups:
            raise ValueError(f"Tool group '{group.name}' is already registered.")
        self._tool_groups[group.name] = group
        return group

    def source_type(
        self,
        metadata_model: type[SourceMetadata] | None = None,
        *,
        id: str | None = None,
        name: str | None = None,
        description: str | None = None,
        metadata_schema: dict[str, Any] | None = None,
    ) -> SourceType | Callable[[type[SourceMetadata]], type[SourceMetadata]]:
        if (
            metadata_model is None
            and id is None
            and name is None
            and metadata_schema is None
        ):
            def decorator(model_cls: type[SourceMetadata]) -> type[SourceMetadata]:
                self._register_source_type(
                    model_cls,
                    id=id,
                    name=name,
                    description=description,
                    metadata_schema=metadata_schema,
                )
                return model_cls

            return decorator
        if metadata_model is None:
            metadata_model = SourceMetadata
        if not issubclass(metadata_model, SourceMetadata):
            raise TypeError("metadata_model must inherit from SourceMetadata.")
        return self._register_source_type(
            metadata_model,
            id=id,
            name=name,
            description=description,
            metadata_schema=metadata_schema,
        )

    def for_source_type(
        self,
        metadata_model: type[SourceMetadata] | None = None,
        *,
        id: str | None = None,
        name: str | None = None,
        description: str | None = None,
    ) -> "AtomAgent":
        source_type_id = id or _metadata_type(metadata_model)
        if source_type_id is None:
            raise ValueError("for_source_type requires an id or a metadata_model with a default 'type'.")
        if not any(registered.id == source_type_id for registered in self.source_types):
            self._register_source_type(
                metadata_model,
                id=source_type_id,
                name=name,
                description=description,
            )
        return self

    def tool_group(
        self,
        name: str,
        *,
        description: str | None = None,
        source_types: SourceType | str | list[SourceType | str] | None = None,
    ) -> ToolGroup:
        return self.add_tool_group(
            ToolGroup(
                name=name,
                description=description,
                source_types=_group_names(source_types),
            )
        )

    def source_provider(self, provider: SourceProvider) -> SourceProvider:
        self._source_provider = provider
        return provider

    def search_provider(self, provider: SearchProvider) -> SearchProvider:
        self._search_provider = provider
        return provider

    def search_sources(self, provider: SearchProvider) -> SearchProvider:
        return self.search_provider(provider)

    async def available_sources(
        self,
        user_id: str | None = None,
        parent_id: str | None = None,
    ) -> list[Source]:
        if user_id is None or self._source_provider is None:
            return [source for source in self.sources if source.metadata.parent_id == parent_id]
        sources = self._source_provider(user_id, parent_id)
        if inspect.isawaitable(sources):
            return await sources
        return sources

    async def search(self, request: SearchRequest | dict[str, Any]) -> list[Source]:
        if not isinstance(request, SearchRequest):
            request = SearchRequest.model_validate(request)
        if self._search_provider is not None:
            results = self._search_provider(request)
            if inspect.isawaitable(results):
                return await results
            return results
        if "search" in self._tools:
            result = await self._tools["search"](**request.model_dump())
            return [Source.model_validate(item) for item in result]
        raise LookupError("No search provider or 'search' tool is registered.")

    def manifest(self) -> Manifest:
        return Manifest(
            name=self.name,
            tools=[ToolSpec.model_validate(tool.spec()) for tool in self.tools],
            tool_groups=self.tool_groups,
            source_types=[self._source_type_manifest(source_type) for source_type in self.source_types],
            sources=self.sources,
        )

    def _source_type_manifest(self, source_type: SourceType) -> SourceType:
        capabilities = set(source_type.capabilities)
        if self._source_provider is not None or self.sources:
            capabilities.add("sources")
            capabilities.add("hierarchy")
        if self._search_provider is not None or "search" in self._tools:
            capabilities.add("search")
        return source_type.model_copy(update={"capabilities": sorted(capabilities)})

    def _register_source_type(
        self,
        metadata_model: type[SourceMetadata] | None,
        *,
        id: str | None,
        name: str | None,
        description: str | None,
        metadata_schema: dict[str, Any] | None = None,
    ) -> SourceType:
        if metadata_model is not None and not issubclass(metadata_model, SourceMetadata):
            raise TypeError("metadata_model must inherit from SourceMetadata.")
        source_type_id = id or _metadata_type(metadata_model)
        if source_type_id is None:
            raise ValueError("source_type requires an id or a metadata_model with a default 'type'.")
        return self.add_source_type(
            SourceType(
                id=source_type_id,
                name=name or source_type_id.replace("_", " ").replace("-", " ").title(),
                description=description,
                metadata_schema=metadata_schema or _model_schema(metadata_model or SourceMetadata),
            )
        )

    def _attach_tool_groups(self, tool_name: str, groups: list[str]) -> None:
        for group_name in groups:
            group = self._tool_groups.get(group_name)
            if group is None:
                raise KeyError(f"Tool group '{group_name}' is not registered.")
            if tool_name not in group.tools:
                group.tools.append(tool_name)

    async def run_tool(
        self,
        tool: str,
        arguments: dict[str, Any] | None = None,
        *,
        runtime: dict[str, Any] | None = None,
    ) -> ToolResult:
        if tool not in self._tools:
            return ToolResult(status="error", tool=tool, error=f"Unknown tool '{tool}'.")
        try:
            result = await self._tools[tool](runtime=runtime, **(arguments or {}))
            return ToolResult(status="ok", tool=tool, result=result)
        except Exception as exc:
            return ToolResult(status="error", tool=tool, error=str(exc))

    async def trigger_tool(self, request: ToolRequest | dict[str, Any]) -> ToolResult:
        if not isinstance(request, ToolRequest):
            request = ToolRequest.model_validate(request)
        result = await self.run_tool(
            request.tool,
            request.arguments,
            runtime={
                "user_id": request.user_id,
                "context": request.context,
                "trace_id": request.trace_id,
            },
        )
        result.trace_id = request.trace_id
        return result

    def app(self, *, title: str | None = None):
        from atom_agent.app import create_app

        return create_app(self, title=title)

    def run(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8000,
        title: str | None = None,
        reload: bool = False,
        log_level: str = "info",
        **uvicorn_options: Any,
    ) -> None:
        import uvicorn

        uvicorn.run(
            self.app(title=title),
            host=host,
            port=port,
            reload=reload,
            log_level=log_level,
            **uvicorn_options,
        )


def _model_schema(model: type[BaseModel] | None) -> dict[str, Any] | None:
    if model is None:
        return None
    return model.model_json_schema()


def _metadata_type(model: type[SourceMetadata] | None) -> str | None:
    if model is None:
        return None
    field = model.model_fields.get("type")
    if field is None or field.default is None:
        return None
    return str(field.default)


def _group_names(values: ToolGroup | SourceType | str | list[ToolGroup | SourceType | str] | None) -> list[str]:
    if values is None:
        return []
    if isinstance(values, str):
        return [values]
    if isinstance(values, ToolGroup):
        return [values.name]
    if isinstance(values, SourceType):
        return [values.id]
    names: list[str] = []
    for value in values:
        if isinstance(value, str):
            names.append(value)
        elif isinstance(value, ToolGroup):
            names.append(value.name)
        else:
            names.append(value.id)
    return list(dict.fromkeys(names))
