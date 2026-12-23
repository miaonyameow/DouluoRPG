"""Shared HTTP lifecycle for native JSON and Server-Sent Events."""

import httpx, json, re
from contextlib import asynccontextmanager


class ProviderError(RuntimeError):
    def __init__(self, status=0, retry_after=None):
        self.retry_after = retry_after
        self.status_code = status
        reason = {
            400: "参数或模型不兼容",
            401: "认证失败",
            403: "权限不足或服务未开通",
            408: "请求超时",
            404: "模型、区域或地址不存在",
            429: "请求限流或配额不足",
        }.get(status, "服务暂时不可用" if status >= 500 else "响应格式异常或连接中断")
        super().__init__(f"模型服务 · {reason}" + (f"（HTTP {status}）" if status else ""))


def model_id(profile):
    name = profile.model_name.removeprefix("models/")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._@:-]{0,199}", name):
        raise ValueError("请填写模型 ID，不含路径和查询参数")
    return name


class NativeClient:
    def __init__(self, streaming):
        self.http = httpx.AsyncClient(timeout=120 if streaming else 90, follow_redirects=False)

    async def close(self):
        await self.http.aclose()


def parse(s):
    try:
        value = json.loads(s)
    except ValueError:
        raise ProviderError() from None
    if not isinstance(value, dict):
        raise ProviderError()
    if "error" in value:
        err = value["error"]
        if not isinstance(err, dict):
            raise ProviderError()
        code = err.get("code") or {
            "overloaded_error": 529,
            "rate_limit_error": 429,
            "api_error": 500,
        }.get(err.get("type"))
        raise ProviderError(code if type(code) is int else 0)
    return value


async def frames(res, stream):
    if not stream or "application/json" in res.headers.get("content-type", ""):
        data = await res.aread()
        if stream and data.lstrip().startswith(b"["):
            try:
                frames_list = json.loads(data)
            except ValueError:
                raise ProviderError() from None
            for obj in frames_list:
                yield parse(json.dumps(obj))
            return
        yield parse(data)
        return
    lines = []
    done = False
    async for line in res.aiter_lines():
        if done:
            continue
        if line.startswith("data:"):
            lines.append(line[5:].lstrip())
        elif not line and lines:
            s = "\n".join(lines)
            lines = []
            if s == "[DONE]":
                done = True
                continue
            yield parse(s)
    if lines and lines != ["[DONE]"]:
        yield parse("\n".join(lines))


@asynccontextmanager
async def post(client, url, headers, payload, stream):
    try:
        async with client.http.stream("POST", url, json=payload, headers=headers) as res:
            if not res.is_success:
                # Only drain bounded error responses. Never retain or echo the body.
                length = res.headers.get("content-length", "")
                if not res.is_stream_consumed and length.isdecimal() and int(length) <= 65536:
                    try:
                        async for _ in res.aiter_raw():
                            pass
                    except httpx.HTTPError:
                        # The status code takes precedence over a truncated error page.
                        pass
                raise ProviderError(res.status_code, res.headers.get("retry-after"))
            yield frames(res, stream)
    except httpx.TimeoutException:
        raise ProviderError(408) from None
    except (httpx.NetworkError, httpx.RemoteProtocolError):
        raise ProviderError(503) from None
    except httpx.HTTPError:
        raise ProviderError() from None
