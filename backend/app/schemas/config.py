from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

AgentRole = Literal["default", "narrator", "state_clerk", "world_director", "danmaku"]


class ApiProfileItem(BaseModel):
    role: AgentRole
    enabled: bool = False
    base_url: str = ""
    api_key: str = ""
    has_api_key: bool = False
    clear_api_key: bool = False
    model_name: str = ""
    extra_params: dict[str, Any] = Field(default_factory=dict)


class ApiProfilesUpdateRequest(BaseModel):
    profiles: list[ApiProfileItem]


class ApiProfilesResponse(BaseModel):
    profiles: list[ApiProfileItem]


class FetchModelsRequest(BaseModel):
    base_url: str = ""
    api_key: str = ""
    role: AgentRole | None = None
    use_saved_key: bool = True


class FetchModelsResponse(BaseModel):
    models: list[str] = Field(default_factory=list)
    error: str | None = None
