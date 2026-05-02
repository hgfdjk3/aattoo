from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import httpx

from atom_core.models import CoreAgentInfo
from atom_core.transport import HttpTransport, drop_none


class AtomCore:
    def __init__(
        self,
        agents: Iterable[CoreAgentInfo | dict[str, Any]] | None = None,
        *,
        timeout: float = 30.0,
        client: httpx.AsyncClient | None = None,
        transport: HttpTransport | None = None,
    ) -> None:
        self.transport = transport or HttpTransport(timeout=timeout, client=client)
        self._agents: dict[str, CoreAgentInfo] = {}
        for agent in agents or []:
            if isinstance(agent, CoreAgentInfo):
                self.add_agent(agent)
            else:
                self.connect_agent(**agent)

    @property
    def agents(self) -> dict[str, CoreAgentInfo]:
        return dict(self._agents)

    def add_agent(self, agent: CoreAgentInfo, *, replace: bool = False) -> CoreAgentInfo:
        if agent.name in self._agents and not replace:
            raise ValueError(f"Agent '{agent.name}' is already connected.")
        self._agents[agent.name] = agent
        return agent

    def connect_agent(
        self,
        name: str,
        provider_url: str,
        *,
        manifest: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        replace: bool = False,
    ) -> CoreAgentInfo:
        return self.add_agent(
            CoreAgentInfo(
                name=name,
                provider_url=provider_url,
                manifest=manifest,
                metadata=metadata or {},
            ),
            replace=replace,
        )

    def disconnect_agent(self, name: str) -> None:
        if name not in self._agents:
            raise KeyError(f"Agent '{name}' is not connected.")
        del self._agents[name]

    def agent(self, name: str) -> CoreAgentInfo:
        if name not in self._agents:
            raise KeyError(f"Agent '{name}' is not connected.")
        return self._agents[name]

    async def refresh_agent(self, name: str) -> CoreAgentInfo:
        info = self.agent(name)
        info.manifest = await self.manifest(name)
        return info

    async def manifest(self, agent: str) -> dict[str, Any]:
        data = await self.transport.get(self.agent(agent).provider_url, "/manifest")
        self.agent(agent).manifest = data
        return data

    async def source_types(self, agent: str) -> list[dict[str, Any]]:
        return await self.transport.get(self.agent(agent).provider_url, "/source-types")

    async def sources(
        self,
        agent: str,
        *,
        user_id: str | None = None,
        parent_id: str | None = None,
    ) -> list[dict[str, Any]]:
        params = drop_none({"user_id": user_id, "parent_id": parent_id})
        return await self.transport.get(self.agent(agent).provider_url, "/sources", params=params)

    async def sub_sources(
        self,
        agent: str,
        *,
        source_id: str,
        user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        params = drop_none({"user_id": user_id})
        return await self.transport.get(
            self.agent(agent).provider_url,
            f"/sources/{source_id}/children",
            params=params,
        )

    async def source_content(
        self,
        agent: str,
        *,
        user_id: str,
        source_id: str,
    ) -> dict[str, Any]:
        return await self.transport.get(
            self.agent(agent).provider_url,
            f"/sources/{source_id}/content",
            params={"user_id": user_id},
        )

    async def search(
        self,
        agent: str,
        *,
        user_id: str,
        query: str,
        source_ids: list[str] | None = None,
        source_type: str | None = None,
        limit: int = 10,
        context: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return await self.transport.post(
            self.agent(agent).provider_url,
            "/search",
            {
                "user_id": user_id,
                "query": query,
                "source_ids": source_ids,
                "source_type": source_type,
                "limit": limit,
                "context": context or {},
            },
        )

    async def trigger_tool(
        self,
        agent: str,
        *,
        user_id: str,
        tool: str,
        arguments: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        return await self.transport.post(
            self.agent(agent).provider_url,
            "/tools/trigger",
            {
                "user_id": user_id,
                "tool": tool,
                "arguments": arguments or {},
                "context": context or {},
                "trace_id": trace_id,
            },
        )

    async def run_tool(self, agent: str, tool_name: str, **arguments: Any) -> dict[str, Any]:
        return await self.transport.post(
            self.agent(agent).provider_url,
            f"/tools/{tool_name}",
            arguments,
        )
