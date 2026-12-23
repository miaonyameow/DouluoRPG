from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

AgentRole = Literal["default", "narrator", "state_clerk", "world_director", "danmaku"]


Rate = float | None


class Pricing(BaseModel):
    currency: Literal["USD", "CNY"] = "USD"
    input: Rate = Field(default=None, ge=0, le=1e8, allow_inf_nan=False)
    output: Rate = Field(default=None, ge=0, le=1e8, allow_inf_nan=False)
    cached: Rate = Field(default=None, ge=0, le=1e8, allow_inf_nan=False)
    write: Rate = Field(default=None, ge=0, le=1e8, allow_inf_nan=False)


class Connection(BaseModel):
    pricing: Pricing = Field(default_factory=Pricing)
    fallback_role: AgentRole | None = None
    protocol: Literal["openai", "vertex", "gemini", "anthropic"] = "openai"
    auth: Literal["key", "service_account", "adc", "express", "relay_bearer", "relay_key"] = "key"
    project: str = Field(default="", max_length=128, pattern=r"^[a-zA-Z0-9-]*$")
    location: str = Field(default="global", pattern=r"^[a-z][a-z0-9-]{0,47}$")

    def validate_target(self, base_url, key):
        from urllib.parse import urlsplit

        if self.auth not in ("service_account", "adc") and (
            key.startswith("{") or "PRIVATE KEY" in key or "\n" in key
        ):
            raise ValueError("请勿将服务账号或私钥填入 API Key")
        if self.protocol != "openai" and base_url:
            try:
                u = urlsplit(base_url)
                valid = (
                    (
                        u.scheme == "https"
                        or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1"))
                    )
                    and u.hostname
                    and not (
                        u.username
                        or u.password
                        or u.query
                        or u.fragment
                        or "\\" in base_url
                        or "{" in u.netloc
                        or "}" in u.netloc
                    )
                )
                _ = u.port
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("中转地址须是 HTTPS 或本机 HTTP，不能带用户、查询参数或锚点")
        if self.protocol == "vertex" and self.auth in ("relay_key", "relay_bearer"):
            if not base_url:
                raise ValueError("请填写中转地址")
            path = base_url.replace("{model}", "").replace("{location}", "").replace("{project}", "")
            if "{" in path or "}" in path or ("{project}" in base_url and not self.project):
                raise ValueError("请检查地址模板及项目 ID")
            return
        if self.protocol == "vertex" and self.auth in ("express", "key"):
            if base_url or (self.auth == "key" and not self.project):
                raise ValueError("官方接口不接受自定义地址，标准模式需填写项目 ID")
            return
        if self.protocol == "vertex":
            if self.auth not in ("adc", "service_account") or base_url or not self.project:
                raise ValueError("Vertex 官方连接需要项目 ID、区域和 Google 凭据，不接受自定义地址")
            if self.auth == "adc" and key:
                raise ValueError("ADC 使用本机 Google 凭据，请清除旧密钥")
            if self.auth == "service_account" and key:
                from app.services.providers.google_native import service_account

                service_account(key)
        elif self.auth != "key":
            raise ValueError("当前协议只支持 API Key")

    def identity(self):
        return (self.protocol, self.auth, self.project, self.location)


class ApiProfileItem(BaseModel):
    connection: Connection = Field(default_factory=Connection)
    role: AgentRole
    enabled: bool = False
    base_url: str = ""
    api_key: str = Field(default="",repr=False)
    has_api_key: bool = False
    clear_api_key: bool = False
    model_name: str = ""
    extra_params: dict[str, Any] = Field(default_factory=dict)


class ApiProfilesUpdateRequest(BaseModel):
    save_as: str | None = Field(default=None, min_length=1, max_length=48)
    profiles: list[ApiProfileItem]


class ApiProfilesResponse(BaseModel):
    profiles: list[ApiProfileItem]


class FetchModelsRequest(BaseModel):
    connection: Connection = Field(default_factory=Connection)
    base_url: str = ""
    api_key: str = Field(default="",repr=False)
    role: AgentRole | None = None
    use_saved_key: bool = True


class FetchModelsResponse(BaseModel):
    models: list[str] = Field(default_factory=list)
    error: str | None = None
