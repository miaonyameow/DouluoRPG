from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

PromptRole = Literal["system", "user", "assistant"]


class PresetSamplingParams(BaseModel):
    temperature: float | None = Field(default=None, ge=0.0, le=2.5)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    max_tokens: int | None = Field(default=None, ge=64, le=32768)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)


class PresetPromptItem(BaseModel):
    identifier: str = ""
    name: str = ""
    role: PromptRole = "system"
    content: str = ""
    enabled: bool = True
    injection_order: int = 0
    marker: bool = False
    flagged: bool = False
    flag_reasons: list[str] = Field(default_factory=list)


class ParseSTPresetRequest(BaseModel):
    name: str = ""
    raw_json: dict[str, Any]


class ParseSTPresetResponse(BaseModel):
    suggested_name: str
    sampling_params: PresetSamplingParams
    prompts: list[PresetPromptItem]
    total_count: int
    recommended_enabled_count: int
    flagged_count: int


class PresetCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    sampling_params: PresetSamplingParams = Field(default_factory=PresetSamplingParams)
    prompts: list[PresetPromptItem] = Field(default_factory=list)
    is_active: bool = False


class PresetUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    sampling_params: PresetSamplingParams | None = None
    prompts: list[PresetPromptItem] | None = None
    is_active: bool | None = None


class PresetResponse(BaseModel):
    id: int
    name: str
    sampling_params: PresetSamplingParams
    prompts: list[PresetPromptItem]
    is_active: bool
    created_at: str
