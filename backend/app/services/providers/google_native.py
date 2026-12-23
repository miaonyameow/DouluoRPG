"""Vertex AI native text generation. OAuth credentials never go to a relay."""

import asyncio, json, re
from .native import NativeClient, post, model_id

SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]


def service_account(key):
    from google.oauth2.service_account import Credentials

    try:
        data = json.loads(key)
        if (
            data.get("type") != "service_account"
            or data.get("token_uri") != "https://oauth2.googleapis.com/token"
            or data.get("universe_domain", "googleapis.com") != "googleapis.com"
        ):
            raise ValueError()
        return Credentials.from_service_account_info(data, scopes=SCOPES)
    except Exception:
        raise ValueError("请使用 Google Cloud 原始服务账号 JSON，检查私钥和 token_uri") from None


class GoogleClient(NativeClient):
    def __init__(self, streaming):
        super().__init__(streaming)
        self.lock = asyncio.Lock()
        self.creds = None

    def refresh(self, p, method, url):
        import google.auth
        from google.auth.transport.requests import Request
        import requests

        if self.creds is None:
            self.creds = (
                service_account(p.api_key)
                if p.connection.auth == "service_account"
                else google.auth.default(scopes=SCOPES)[0]
            )
        headers = {}
        with requests.Session() as session:
            self.creds.before_request(Request(session=session), method, url, headers)
        return headers

    async def headers(self, p, *, method="POST", url=None):
        if p.connection.auth == "relay_bearer":
            return {"Authorization": "Bearer " + p.api_key}
        if p.connection.auth in ("key", "express", "relay_key"):
            return {"x-goog-api-key": p.api_key}
        async with self.lock:
            try:
                return await asyncio.to_thread(self.refresh, p, method, url or endpoint(p, False))
            except Exception:
                raise RuntimeError("Google 鉴权失败，请检查服务账号或本机 ADC 登录及网络") from None


def build(profile, *, streaming):
    return GoogleClient(streaming)


def vertex_host(location):
    prefix = "" if location == "global" else location + "-"
    return f"https://{prefix}aiplatform.googleapis.com"


async def list_vertex_models(profile):
    """Model Garden lists candidates, not the project's generation permissions."""
    c = profile.connection
    if c.protocol != "vertex" or c.auth not in ("adc", "service_account", "key", "express"):
        raise ValueError("仅支持 Vertex 官方连接")
    location = "global" if c.auth == "express" else c.location
    url = vertex_host(location) + "/v1beta1/publishers/google/models"
    client = GoogleClient(streaming=False)
    try:
        headers = await client.headers(profile, method="GET", url=url)
        if c.auth in ("adc", "service_account"):
            headers.setdefault("x-goog-user-project", c.project)
        params = {"pageSize": 100}
        result = set()
        seen = set()
        while True:
            response = await client.http.get(url, headers=headers, params=params, timeout=12)
            response.raise_for_status()
            page = response.json()
            for item in page.get("publisherModels", []):
                name = item.get("name", "").removeprefix("publishers/google/models/")
                if not re.fullmatch(r"gemini-[a-zA-Z0-9._@-]+", name):
                    continue
                if re.search(r"-(embedding|image|live|tts|audio|robotics)(-|$)", name):
                    continue
                result.add(name)
            token = page.get("nextPageToken")
            if not token:
                return sorted(result)
            if token in seen:
                raise ValueError("Vertex 目录分页异常")
            seen.add(token)
            params["pageToken"] = token
    finally:
        await client.close()


def endpoint(p, stream):
    c = p.connection
    action = "streamGenerateContent?alt=sse" if stream else "generateContent"
    if c.protocol == "gemini":
        return f"{studio_root(p.base_url)}/models/{model_id(p)}:{action}"
    if c.auth == "express":
        return f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model_id(p)}:{action}"
    if c.auth in ("relay_key", "relay_bearer"):
        c.validate_target(p.base_url, p.api_key)
        root = p.base_url.rstrip("/").replace("{location}", c.location).replace("{project}", c.project)
        if "{model}" in root:
            return root.replace("{model}", model_id(p)) + ":" + action
        if not root.endswith(("/v1", "/v1beta1", "/v1beta", "/models")):
            root += "/v1"
        if not root.endswith("/models"):
            if c.project:
                root += f"/projects/{c.project}/locations/{c.location}"
            root += "/publishers/google/models"
        return f"{root}/{model_id(p)}:{action}"
    root = f"{vertex_host(c.location)}/v1/projects/{c.project}/locations/{c.location}"
    return f"{root}/publishers/google/models/{model_id(p)}:{action}"


def thinking_config(model_name, params):
    model = model_name.removeprefix("models/").lower()
    gemini4 = model.startswith("gemini-4-")
    effort = params.get("reasoning_effort")
    budget = params.get("thinking_budget")
    config = {}
    if gemini4:
        # Adapt the merged request only. Saved budgets still apply on older models.
        if effort == "minimal":
            effort = "low"
        if effort == "xhigh" and not model.startswith(("gemini-4-neon", "gemini-4-hydrogen")):
            effort = "high"
        if effort in ("low", "medium", "high", "xhigh"):
            config["thinkingLevel"] = effort.upper()
    elif effort in ("minimal", "low", "medium", "high"):
        config["thinkingLevel"] = effort.upper()
    elif params.get("thinking_enabled") and budget is not None:
        config["thinkingBudget"] = max(0, int(budget))
    if params.get("thought_summary") and (config or gemini4):
        config["includeThoughts"] = True
    return config


def payload(profile, messages, sampling_overrides, temperature):
    system = []
    contents = []
    for m in messages:
        if m["role"] == "system":
            system.append({"text": m["content"]})
        else:
            role = "model" if m["role"] == "assistant" else "user"
            if not contents or contents[-1]["role"] != role:
                contents.append({"role": role, "parts": []})
            contents[-1]["parts"].append({"text": m["content"]})
    params = {**profile.extra_params, **(sampling_overrides or {})}
    if temperature is not None:
        params["temperature"] = temperature
    config = {
        dest: params[key]
        for key, dest in [
            ("temperature", "temperature"),
            ("top_p", "topP"),
            ("max_tokens", "maxOutputTokens"),
            ("frequency_penalty", "frequencyPenalty"),
            ("presence_penalty", "presencePenalty"),
        ]
        if params.get(key) not in (None, "")
    }
    from .structured import output

    structured, schema = output(profile)
    if structured:
        config["responseMimeType"] = "application/json"
    if schema:
        config["responseJsonSchema"] = schema
    thinking = thinking_config(profile.model_name, params)
    if thinking:
        config["thinkingConfig"] = thinking
    body = {"contents": contents, "generationConfig": config}
    if system:
        body["systemInstruction"] = {"parts": system}
    return body


async def events(client, profile, messages, *, call, stream, sampling_overrides, temperature):
    body = payload(profile, messages, sampling_overrides, temperature)
    url = endpoint(profile, stream)
    headers = await client.headers(profile)
    async with post(client, url, headers, body, stream) as items:
        last_reason = None
        async for item in items:
            # A streaming response may include the version in only one frame.
            version = item.get("modelVersion")
            if isinstance(version, str) and version.strip():
                call.model_version = version.strip()
            usage = item.get("usageMetadata")
            if usage:
                call.input_tokens = usage.get("promptTokenCount", call.input_tokens)
                call.cached_tokens = usage.get("cachedContentTokenCount", call.cached_tokens)
                call.thought_tokens = usage.get("thoughtsTokenCount", call.thought_tokens)
                if "candidatesTokenCount" in usage or "thoughtsTokenCount" in usage:
                    call.output_tokens = usage.get("candidatesTokenCount", 0) + usage.get(
                        "thoughtsTokenCount", 0
                    )
            if item.get("promptFeedback", {}).get("blockReason"):
                yield "finish", "content_filter"
                return
            for choice in item.get("candidates", [])[:1]:
                for part in choice.get("content", {}).get("parts", []):
                    if part.get("text"):
                        yield ("reasoning" if part.get("thought") else "content"), part["text"]
                reason = choice.get("finishReason")
                if reason:
                    last_reason = {"STOP": "stop", "MAX_TOKENS": "length"}.get(reason, "content_filter")
        if last_reason:
            yield "finish", last_reason


def studio_root(url):
    root = (url or "https://generativelanguage.googleapis.com").rstrip("/")
    return root if root.endswith(("/v1beta", "/v1", "/v1alpha")) else root + "/v1beta"


async def list_models(client, base, key):
    token = None
    result = set()
    for _ in range(10):
        response = await client.get(
            studio_root(base) + "/models",
            headers={"x-goog-api-key": key},
            params={"pageToken": token} if token else {},
        )
        response.raise_for_status()
        obj = response.json()
        for item in obj.get("models", []):
            if "generateContent" in item.get("supportedGenerationMethods", []):
                result.add(item["name"].removeprefix("models/"))
        token = obj.get("nextPageToken")
        if not token:
            break
    return sorted(result)
