from __future__ import annotations

from pydantic import BaseModel

from atom_agent import AtomAgent, SearchRequest, Source, SourceContent, SourceMetadata


class DriveMetadata(SourceMetadata):
    type: str = "drive"
    owner: str
    mime_type: str = "text/plain"
    snippet: str | None = None
    score: float | None = None


class DriveContent(BaseModel):
    text: str
    word_count: int


agent = AtomAgent(name="example-drive-provider").for_source_type(
    description="Example hierarchical drive datasource",
    metadata_model=DriveMetadata,
    content_model=DriveContent,
)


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

    return [
        Source(
            id="folder-roadmap",
            name="Roadmap Folder",
            metadata=DriveMetadata(owner=user_id),
        )
    ]


@agent.content_provider
async def content_for_source(user_id: str, source_id: str) -> SourceContent:
    documents = {
        "doc-q2-roadmap": "Focus on search quality, source hierarchy, and tool execution.",
        "doc-launch-plan": "Invite beta users, monitor usage, and collect feedback.",
    }
    text = documents.get(source_id, "")
    return SourceContent(
        source_id=source_id,
        content=DriveContent(text=text, word_count=len(text.split())),
        metadata=DriveMetadata(owner=user_id),
    )


@agent.search_sources
async def search_drive(request: SearchRequest) -> list[Source]:
    return [
        Source(
            id="doc-q2-roadmap"+request.query,
            name="Q2 Roadmap",
            metadata=DriveMetadata(
                parent_id="folder-roadmap",
                owner=request.user_id,
                mime_type="text/markdown",
                snippet=f"Matched '{request.query}' in the roadmap document.",
                score=0.96,
            ),
        )
    ][: request.limit]


@agent.tool(description="Summarize one source by id")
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
