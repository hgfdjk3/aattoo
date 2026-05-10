from __future__ import annotations

from atom_agent import AtomAgent, SearchRequest, Source, SourceMetadata


class DriveSourceMetadata(SourceMetadata):
    type: str = "drive"
    owner: str
    mime_type: str = "text/plain"


agent = AtomAgent(name="example-drive-provider")
drive_type = agent.source_type(id="drive", name="Drive", description="Example hierarchical drive datasource")


class DriveMetadata(DriveSourceMetadata):
    pass


@agent.source_provider
async def sources_for_user(user_id: str, parent_id: str | None = None) -> list[Source]:
    if parent_id == "folder-roadmap":
        return [
            Source(
                id="doc-q2-roadmap",
                name="Q2 Roadmap",
                metadata=DriveMetadata(
                    parent_id="folder-roadmap",
                    owner=user_id,
                    mime_type="text/markdown",
                ),
            ),
            Source(
                id="doc-launch-plan",
                name="Launch Plan",
                metadata=DriveMetadata(parent_id="folder-roadmap", owner=user_id),
            ),
        ]

    return [Source(id="folder-roadmap", name="Roadmap Folder", metadata=DriveMetadata(owner=user_id))]


@agent.search_sources
async def search_drive(request: SearchRequest) -> list[Source]:
    return [
        Source(
            id="doc-q2-roadmap",
            name="Q2 Roadmap",
            metadata=DriveMetadata(
                parent_id="folder-roadmap",
                owner=request.user_id,
                mime_type="text/markdown",
            ),
        )
    ][: request.limit]


document_tools = agent.tool_group("document-tools", description="Document tools", source_types=drive_type)


@agent.tool(description="Summarize one source by id", groups=document_tools)
async def summarize(source_id: str, user_id: str) -> dict[str, str]:
    summaries = {
        "doc-q2-roadmap": "Q2 focuses on search quality, hierarchy, and tool execution.",
        "doc-launch-plan": "Launch starts with beta users, usage monitoring, and feedback.",
    }
    return {
        "source_id": source_id,
        "user_id": user_id,
        "summary": summaries.get(source_id, "No summary available."),
    }


app = agent.app()


if __name__ == "__main__":
    agent.run(port=8000)
