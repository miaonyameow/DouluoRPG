# 斗罗手记 · DouluoRPG

一款在本机浏览器运行的中文 AI 文字角色扮演游戏。你可以设计自己的魂师，在三个时代中选择开局，安排一周的修炼生活，或用一句自由行动改变一段故事。关键判定由程序掷骰，模型依据结果续写剧情。

**v0.5.9 支持四种模型协议。** Windows 本体可以独立运行，三个玩法 MOD 可在下方按需下载。

## 在 Windows 上游玩

1. 下载 [Windows 本体 v0.5.9](https://github.com/miaonyameow/DouluoRPG/releases/download/v0.5.9/DouluoRPG-v0.5.9-core-win.zip)。GitHub 自动生成的 Source code 压缩包需要自行构建前端。
2. 安装 Python 3.10 或更高版本，确保在命令行能运行 `python` 或 `py -3`。
3. 将压缩包完整解压到新的可写目录，双击 `一键启动.bat`。首次启动需要联网安装 Python 依赖。游戏页面会在浏览器打开，游玩时请保留终端窗口。
4. 可先体验试玩序章。正式剧情需要在「设置 → 模型」选择 OpenAI 兼容、Google Vertex AI、Gemini AI Studio 或 Anthropic Messages，配置自己的模型与凭据。详见 [模型接入指南](MODEL_GUIDE.md)。模型服务可能收费。

可在设置中为叙事、结算、世界与弹幕分配不同服务，保存本机模型方案，指定故障切换目标，并按自填单价估算费用。服务账号文件和 API Key 会随模型方案保存在本机数据库，请勿公开分享。Vertex 推荐使用本机 ADC。

## 第一段旅程

- 在「人间志 → 计划」安排冥想、研读和休整。默认使用「真实大陆」，时间随游戏行动推进，关闭游戏后暂停。
- 在「城事」申请入学。积满 6 学分，到「世事」应考。也可以做地方差事、竞争拨款，或离开学院闯荡。
- 收到求援时可以亲赴、支援、延期或放弃。错过的事件可能留下后续影响，在「风闻」走访证人、核对物证可以发现新的解决办法。
- 在「书信」约定见面、寄送金币或信物。伙伴会因信任、旧怨和伤势决定是否与你并肩作战。
- 在书架的「命运树」留下锚点，开辟独立分支，对照不同选择的结果。

## 安装和管理 MOD

| 下载 MOD（v1.1.1） | 适用开局 | 玩法 |
| --- | --- | --- |
| [沧月九尾天狐](https://github.com/miaonyameow/DouluoRPG/releases/download/v0.5.9/cangyue_fox-v1.1.1.zip) | 三个时代均可 | 遇见化形重修的苏沧月，追踪九尾解封与天劫感应。 |
| [双太刀剑豪](https://github.com/miaonyameow/DouluoRPG/releases/download/v0.5.9/twin_katana-v1.1.1.zip) | 建议新建角色 | 执白露与红时雨，用心魔试炼与刀铭替代常规魂环成长。 |
| [小霍娘](https://github.com/miaonyameow/DouluoRPG/releases/download/v0.5.9/xiao_huo_niang-v1.1.1.zip) | 斗罗二 | 将霍雨浩改写为霍雨瞳，可追踪身份线索，也可亲自扮演她。 |

本体的 `mods/` 目录初始为空。下面的安装步骤适用于以上三个 ZIP。开发者可在源码的 `examples/` 目录找到另外三个教学示例。

1. 打开「工具 → 管理 MOD」，选择或拖入单个 ZIP。也可把解压好的扩展文件夹放入 `mods/`，点击「重新扫描」。两种方式均无需 Node.js。初次启动尚无存档时也能安装。
2. 阅读作者、版本和前置项。**只信任自己确认来源的代码包**。代码在本机进程与游戏页面运行，可以访问本机文件和敏感数据。安装和信任按本机生效，启用按存档生效。
3. 新建冒险时选择扩展，或在现有存档中启用。管理器可导出启用方案，建档第一步可导入版本一致的方案。方案只有 ID 与版本，不携带程序或角色。
4. 暂停使用请先停用。卸载文件后，仍依赖该扩展的存档会进入只读状态。重新安装相应版本可恢复，或创建无扩展的本体副本，原档保留。副本不含扩展状态与旧回溯点，已经写入的剧情、物品和人物仍会保留。

参见 [扩展制作与迁移指南](MOD_DEV_GUIDE.md)，了解兼容范围、更新恢复和本地验收。

## 存档与隐私

存档与接口配置保存在本机 `data/game.db`。模型服务将接收生成所需的剧情、设定和请求凭据，请选择可信服务。不要公开上传游戏数据库、私人备份或密钥。

更新前请先导出重要存档，使用新目录解压。另行备份 `mods/` 和原始安装包，换目录后重新确认信任。旧档请保留原环境备份。单档导出不会包含全部分支与锚点。

## 从源代码构建

推荐 Python 3.11+ 和 Node.js 22.18+。在仓库根目录使用 PowerShell 执行以下命令。

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

打开 [本地游戏](http://127.0.0.1:8000)。停止服务后可执行测试和打包。

```powershell
npm test --prefix frontend
Push-Location backend
.venv/Scripts/python.exe -B -m unittest discover -s tests
Pop-Location
backend/.venv/Scripts/python.exe -B scripts/build_release.py
```

发布包生成在 `release/`。可运行 `scripts/soak_release.py` 对打包结果进行本地千回合测试，使用临时数据库和模拟模型服务。
