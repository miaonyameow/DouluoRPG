# 斗罗手记 · 多模型接入指南

适用于 v0.5.9。打开「设置 → 模型」，先配置默认模型。旧版 OpenAI 兼容设置会自动保留。手动输入模型名时，使用服务商在当前项目和区域提供的实际 ID。

## 选择接口

| 接口 | 填写方式 | 原生请求 |
| --- | --- | --- |
| OpenAI 兼容 | 服务地址、API Key、模型名。使用 OpenAI 官方服务可留空地址 | Chat Completions |
| Vertex AI 官方 | 项目 ID、区域、Google Cloud 凭据与模型 ID | generateContent / streamGenerateContent |
| Vertex AI Express Mode | Express API Key 与模型 ID | 全球简化路径 |
| Vertex AI 中转 | 可信的中转地址、中转密钥、模型 ID，按需填写项目与区域 | 支持 Bearer 或 x-goog-api-key |
| Gemini AI Studio | Gemini API Key 与模型 ID，默认使用官方 v1beta | generateContent / streamGenerateContent |
| Anthropic Messages | Anthropic API Key 与模型 ID，默认使用官方 v1 | Messages |

### Vertex 鉴权

1. 推荐使用本机应用默认凭据（ADC）。在本机安装并配置 Google Cloud CLI，运行 `gcloud auth application-default login`，或让 `GOOGLE_APPLICATION_CREDENTIALS` 指向可信的本机凭据文件。启动游戏时应能访问对应的环境配置。输入项目 ID 和支持该模型的区域，例如 `global`。先确认项目已开通所需服务和权限。
2. 服务账号可选择原始 JSON 文件，应用会尝试读取项目 ID。后端通过 Google Auth 在请求前检查并刷新授权。不要把 JSON 或私钥粘贴到普通密钥框，也不要交给中转站。
3. Google Cloud 标准 API Key 模式保留项目和区域。Express Mode 使用对应的 API Key，不要求项目与区域。凭据可用范围取决于 Google 账号和服务配置。
4. 第三方 Vertex 原生中转选择与服务商相符的认证头。以 `https://relay.example/v1` 为例，项目留空时自动补全 `/publishers/google/models/模型ID`，填写项目后还会加上项目及区域。若中转有独立前缀，可填 `https://relay.example/v1/projects/{project}/locations/{location}/publishers/google/models/{model}`。末尾不要写方法名、问号或密钥。地址需为 HTTPS 或本机回环 HTTP。若中转只提供 `/chat/completions`，请选择 OpenAI 兼容。

参考 [Google ADC](https://cloud.google.com/docs/authentication/provide-credentials-adc)、[Vertex API Key](https://cloud.google.com/vertex-ai/generative-ai/docs/start/api-keys)、[Gemini](https://ai.google.dev/api/generate-content) 与 [Anthropic](https://platform.claude.com/docs/en/api/messages/create) 官方文档。

## 验证、路由与恢复

- 「保存并单测当前模型」先保存全部编辑，再向选中的独立连接发送一条短请求，测试时禁用备用连接。「保存并测试生成」检查叙事和结算的实际路由。两种测试都不发送玩家存档，但可能计费。
- 测试成功后，Vertex 和 Gemini AI Studio 会并排显示请求的模型 ID 和服务端返回的 `modelVersion`。联合测试分行显示叙事和结算结果，若发生故障切换则显示成功响应的连接。名称不同可能源于版本后缀、别名或转发。若显示「未收到 modelVersion」，就无法据此核实版本。
- 默认连接供未配置独立端点的角色使用。弹幕按弹幕、结算、默认的顺序查找可用配置。独立角色继承全局生成参数，可覆盖。
- 「模型名称」按协议列出常用模型，也可选「自定义模型名称」手填 ID。OpenAI 兼容、Gemini AI Studio 和 Anthropic 可点「读取模型列表」。读取列表不会替换已填名称。
- Vertex 与 AI Studio 的常用模型列表不同。已有设置会保留原模型 ID。实际可用型号、权限与计费请以服务商控制台为准。
- Vertex 官方连接可点「读取 Vertex 目录」，分页查询 [Model Garden](https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/rest/v1beta1/publishers.models/list) 的 Gemini 文本候选模型。目录不验证生成权限，不发起生成请求。能否调用取决于项目、区域与服务商授权。目录读取失败时仍可选择常用模型或手填 ID。Vertex 中转不查询 Google 目录，请以中转商提供的 ID 为准。
- 故障切换默认关闭。指定后，发生限流、超时或临时服务故障且尚未收到内容时，允许将同一请求发送给另一个已配置的角色连接。备用服务会看到原请求内容，可能再次计费。最多切换一次，认证失败、内容过滤、已返回思考或正文的请求不会跨服务重放。限流时按 Retry-After 暂停，未提供时默认 30 秒。
- 如果报错，请先单测目标连接。401 检查凭据，403 检查项目权限与服务状态，404 检查模型和区域，429 等待恢复或核对配额。遇到服务不支持思考或结构化参数，可清空相应参数并选择「仅提示词」。
- Google 默认对需要 JSON 的任务启用原生 JSON，导演大纲和弹幕可附严格 Schema。结算保留可变 MOD 字段并由游戏校验。OpenAI 兼容和 Anthropic 默认保留提示词模式，可为支持的模型选择 Schema。Anthropic 仅对有封闭 Schema 的任务启用。普通叙事与记忆摘要保持文本。
- 思考强度优先于预算。Google 按模型选择支持的等级或预算。Claude 的自适应模式和手动预算需选用相应模型。服务商自定义 extra_body 只用于 OpenAI 兼容。未确认支持时保持默认。
- Vertex 和 Gemini AI Studio 的 Gemini 4 模型使用推理强度。Neon、Hydrogen 支持低、中、高、超高，Carbon、Argon 最高支持高。发送请求时，旧配置的极低按低处理，不支持的超高按高处理，固定思考预算不发送。仅有预算时使用模型默认强度。原设置会保留，切回支持预算的模型后仍可使用。
- 可为每个连接填写每百万 Token 的价格，输入与输出都填写才会估算。读取或写入缓存未填单价时按输入单价，思考量已在输出内计入。不同币种分别汇总，只保留本次运行的最近 200 次调用。价格阶梯、赠送、税费和服务商附加费不计入，最终以服务商账单为准。

## 本机数据

本机方案包含全部角色连接、参数和凭据。应用方案会覆盖当前设置，删除方案不会删除当前凭据，清空当前凭据也不会清空以前保存的方案。本机 SQLite 数据库没有额外加密，切勿上传。优先使用 ADC，避免保留长期私钥。仅安装可信的可执行 MOD。

## 开发者验收

在仓库根目录完成前后端依赖安装后运行以下命令。混合模式使用隔离数据库和本机 HTTP 模拟服务，四种协议每 250 回合轮换一次，无需云端密钥。

```powershell
backend/.venv/Scripts/python.exe -B scripts/build_release.py
backend/.venv/Scripts/python.exe -B scripts/soak_release.py --mixed
backend/.venv/Scripts/python.exe -B scripts/soak_routing.py
```
