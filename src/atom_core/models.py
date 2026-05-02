from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CoreAgentInfo:
    name: str
    provider_url: str
    manifest: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.provider_url = self.provider_url.rstrip("/")
