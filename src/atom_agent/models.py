from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializeAsAny, field_validator


class SourceMetadata(BaseModel):
    type: str
    parent_id: str | None = None
    description: str | None = None
    uri: str | None = None

    def with_parent(self, parent_id: str | None) -> "SourceMetadata":
        return self.model_copy(update={"parent_id": parent_id})


class Source(BaseModel):
    id: str
    name: str
    metadata: SerializeAsAny[SourceMetadata]

    @field_validator("metadata", mode="before")
    @classmethod
    def validate_metadata(cls, value: Any) -> Any:
        if isinstance(value, SourceMetadata):
            return value
        return value


class SourceType(BaseModel):
    id: str
    name: str
    description: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    content_schema: dict[str, Any] | None = None
    metadata_schema: dict[str, Any] | None = None


class SourceContent(BaseModel):
    source_id: str
    content_type: str = "text/plain"
    content: Any
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("metadata", mode="before")
    @classmethod
    def dump_metadata_model(cls, value: Any) -> Any:
        if isinstance(value, BaseModel):
            return value.model_dump()
        return value

    @field_validator("content", mode="before")
    @classmethod
    def dump_content_model(cls, value: Any) -> Any:
        if isinstance(value, BaseModel):
            return value.model_dump()
        return value


class SearchRequest(BaseModel):
    user_id: str
    query: str
    source_ids: list[str] | None = None
    source_type: str | None = None
    limit: int = 10
    context: dict[str, Any] = Field(default_factory=dict)


class ToolSpec(BaseModel):
    name: str
    description: str | None = None
    input_schema: dict[str, Any]
    output_schema: dict[str, Any] | None = None


class ToolRequest(BaseModel):
    user_id: str
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    context: dict[str, Any] = Field(default_factory=dict)
    trace_id: str | None = None


class ToolResult(BaseModel):
    status: Literal["ok", "error"] = "ok"
    tool: str
    result: Any = None
    error: str | None = None
    trace_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)




class Manifest(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str
    tools: list[ToolSpec]
    source_types: list[SourceType]
    sources: list[Source]
