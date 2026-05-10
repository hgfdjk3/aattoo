from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any, get_type_hints

from pydantic import BaseModel, create_model

EMPTY = inspect.Signature.empty
RUNTIME_PARAMETER_NAMES = {"user_id", "context", "trace_id"}


class Tool:
    def __init__(
        self,
        func: Callable[..., Any] | Callable[..., Awaitable[Any]],
        *,
        name: str | None = None,
        description: str | None = None,
        groups: list[str] | None = None,
    ) -> None:
        self.func = func
        self.name = name or func.__name__
        self.description = description or inspect.getdoc(func)
        self.groups = list(dict.fromkeys(groups or []))
        self.signature = inspect.signature(func)
        self.input_model = self._build_input_model()
        self.output_model = self._build_output_model()

    async def __call__(self, runtime: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        parsed = self.input_model(**kwargs)
        call_kwargs = parsed.model_dump()
        runtime = runtime or {}
        for name in self.runtime_parameters:
            if name in runtime:
                call_kwargs[name] = runtime[name]
        result = self.func(**call_kwargs)
        if inspect.isawaitable(result):
            return await result
        return result

    @property
    def runtime_parameters(self) -> set[str]:
        return {
            name
            for name, parameter in self.signature.parameters.items()
            if name in RUNTIME_PARAMETER_NAMES
            and parameter.kind
            not in {
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            }
        }

    def spec(self) -> dict[str, Any]:
        output_schema = None
        if self.output_model is not None:
            output_schema = self.output_model.model_json_schema()
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_model.model_json_schema(),
            "output_schema": output_schema,
            "groups": self.groups,
        }

    def _build_input_model(self) -> type[BaseModel]:
        hints = get_type_hints(self.func)
        fields: dict[str, tuple[Any, Any]] = {}
        for name, parameter in self.signature.parameters.items():
            if name in RUNTIME_PARAMETER_NAMES:
                continue
            if parameter.kind in {
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            }:
                continue
            annotation = hints.get(name, Any)
            default = ... if parameter.default is EMPTY else parameter.default
            fields[name] = (annotation, default)
        return create_model(f"{self.name.title().replace('_', '')}Input", **fields)

    def _build_output_model(self) -> type[BaseModel] | None:
        hints = get_type_hints(self.func)
        return_type = hints.get("return")
        if return_type is None or return_type is Any:
            return None
        return create_model(
            f"{self.name.title().replace('_', '')}Output",
            result=(return_type, ...),
        )
