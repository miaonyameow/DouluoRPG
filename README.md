# 斗罗手记 · DouluoRPG

一款在本机浏览器运行的中文 AI 文字角色扮演游戏。你可以设计自己的魂师，在三个时代中选择开局，安排一周的修炼生活，或用一句自由行动改变一段故事。关键判定由程序掷骰，模型依据结果续写剧情。

**当前公开版本为 v0.3.19 本体版。** 仓库和 Windows 包均不附带 MOD，保留通用扩展接口。

## 在 Windows 上游玩

1. 在 [Releases](https://github.com/miaonyameow/DouluoRPG/releases/latest) 的 Assets 中下载 `DouluoRPG-v0.3.19-core-win.zip`。GitHub 自动生成的 Source code 压缩包需要自行构建前端。
2. 安装 Python 3.10 或更高版本，确保在命令行能运行 `python` 或 `py -3`。
3. 将压缩包完整解压到新的可写目录，双击 `一键启动.bat`。首次启动需要联网安装 Python 依赖。游戏页面会在浏览器打开，游玩时请保留终端窗口。
4. 可先体验试玩序章。正式剧情需要在「设置 → 模型」配置 OpenAI 兼容服务的地址、模型及自己的 API Key。模型服务可能收费。

## 第一段旅程

- 在「人间志 → 计划」安排冥想、研读和休整。默认使用「真实大陆」，时间随游戏行动推进，关闭游戏后暂停。
- 在「城事」申请入学。积满 6 学分，到「世事」应考。也可以做地方差事、竞争拨款，或离开学院闯荡。
- 收到求援时可以亲赴、支援、延期或放弃。错过的事件可能留下后续影响，在「风闻」走访证人、核对物证可以发现新的解决办法。
- 在「书信」约定见面、寄送金币或信物。伙伴会因信任、旧怨和伤势决定是否与你并肩作战。
- 在书架的「命运树」留下锚点，开辟独立分支，对照不同选择的结果。

## 存档与隐私

存档与接口配置保存在本机 `data/game.db`。模型服务将接收生成所需的剧情、设定和请求凭据，请选择可信服务。不要公开上传游戏数据库、私人备份或密钥。

更新前请先导出重要存档，使用新目录解压。依赖 MOD 的旧存档请保留原环境游玩。单档导出不会包含全部分支与锚点。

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
