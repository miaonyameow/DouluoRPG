from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VERSION = "v" + json.loads((PROJECT_ROOT / "frontend/package.json").read_text(encoding="utf-8"))["version"]
RELEASE_NAME = f"DouluoRPG-{VERSION}-core-win"
RELEASE_DIR = PROJECT_ROOT / "release"
STAGE_DIR = RELEASE_DIR / RELEASE_NAME
ZIP_PATH = RELEASE_DIR / f"{RELEASE_NAME}.zip"

SEED_DATA_FILES = [
    "seed_worldbook.json",
    "seed_world_events.json",
    "seed_minor_events.json",
    "seed_martial_souls.json",
    "seed_special_talents.json",
    "seed_soul_naming_guide.json",
]

README_CONTENT = f"""# 斗罗手记 AI 跑团（{VERSION} Release）

## 快速开始
1. Windows 需安装 Python 3.10 或更高版本，首次启动时联网安装依赖，无需 Node.js。
2. 完整解压到新的可写目录，双击 一键启动.bat。关闭控制台将停止服务。
3. 可以先体验试玩序章。正式游玩请在设置中配置自己的模型服务及 API Key，使用可能收费。

## V0.5.9 多模型协议
设置 → 模型中可选 OpenAI 兼容、Google Vertex AI、Gemini AI Studio 和 Anthropic Messages。切换协议后重新填写凭据。
Vertex 推荐使用本机 ADC。也可选择服务账号 JSON、标准 API Key、Express Mode 或原生中转。中转只填写中转密钥。
本机模型方案和当前配置均可能包含凭据，请勿分享游戏数据库。启用备用模型后剧情可能发送到另一服务并产生费用。
详细说明见 MODEL_GUIDE.md。

## 可选 MOD
在 https://github.com/miaonyameow/DouluoRPG/releases/tag/{VERSION} 单独下载所需的 ZIP，无需解压。
- 沧月九尾天狐适用于三个时代，可结识苏沧月。
- 双太刀剑豪会替换常规魂环成长，建议新建角色时启用。
- 小霍娘适用于斗罗二，可追踪霍雨瞳的身份线索，也可亲自扮演她。

## 外部扩展
在工具 → 管理 MOD 中选择 ZIP 或拖入文件，安装后在存档内启用。扩展也可以直接放入游戏根目录的 mods 文件夹，然后重新扫描。
代码型扩展可访问本机、密钥和游戏数据，仅信任你了解的作者。卸载后重启程序可清除已执行的代码。
升级前备份 data 和 mods。新目录中放回原有 mods 后重新确认信任。缺失依赖时可以阅读、重新安装或创建本体副本。
停用会保留角色的扩展状态和已经发生的世界变化。本体副本不含扩展状态与旧回溯点。

## V0.3.19 世界自主运行与人物命运

人间志的「世事」管理危机、考试、邀约和人生抉择。介入需要将行动发送并完成结算。默认真实大陆，过期会留下后果。
在城事申请入学，三学期后毕业。在风闻走访证人和核对物证。书信可寄送金币或信物，年表保留流转记录。
自由战斗可点名同地伙伴与多个对手，角色有权拒绝协同。获胜后对手可能花时间和积蓄研究拆招。

## V0.3.9 世界沉浸与人物生命力

行动栏的「人间志」可安排七日循环、查阅故人和风闻、寄信记约、接取地方差事、查看战局和年表。
默认采用「真实大陆」。在「规则」中可切换档位或逐项微调，关闭重要消息暂停可能导致失约。
生活计划先填入行动栏，发送后才推进。暂停时可以继续余程。履约由玩家在「书信」确认。

## V0.2.9 魂师成长
- 使用输入栏上方的「魂师成长」安排修炼、休整、切磋和研究，点选后发送执行。达到魂环瓶颈可追踪魂兽、邀请护法、狩猎、吸收。无环武魂有独立突破条件。
- 普通叙事维持原流程。风险行动会尝试使用上回合的判定方案，复杂行动可能多调用一次结算模型。加「判定」可主动申请。暗骰不显示。
- 剧情、标准、硬核三档对 D20 的修正为 +3、0、−3。难度保存在角色中。透明、沉浸、小说显示方式保存在浏览器。
- 普通重写沿用原骰。最新回合公开失败或付出代价后，可使用 1 命运点重掷一次，新结果可能更差。未结束的切磋可选「结束切磋」。
- 魂技研究最多 24 项。单次研究消耗 5 点魂力并积累进度，满 100 后写入主武魂。学会后可演练和用于切磋。
- 机缘在至少七天的训练或成功狩猎后判定，每次 5%，连续未触发则第 20 次保底。

## 冒险与阅读
- 新建冒险可选择快速、标准、命运或自由建卡。命运开局的武魂和先天魂力在本地抽取，可重抽。试玩序章不调用模型，进入正式剧情需要配置模型。
- 草稿只在当前浏览器、当前地址自动保存。公用设备离开前请清空草稿。没有配置模型也可先保存角色。设置中的「保存并测试生成」会发起叙事和结算短请求，可能产生费用。
- 「本回合节奏」提供慢镜头、推进、蒙太奇、只看结果和临时导演指令。每次发送后重置。正文末尾的回合札记记录结算时的可见变化，不包含后台推演或后续手动编辑。
- 正文末尾点星标收藏该回合，也可先选择一段原文。每回合保留一个摘录，最多 1000 字。修改正文或重写后原摘录移除。重新载入已有三回合的存档时可看到前情回顾。
- 在冒险书架打开「命运树」，为当前状态或仍可回溯的回合末状态保留锚点。锚点包含完整历史，按需创建并单独导出。锚点不随回合过期，单档大小限制与备份相同。
- 「开辟分支」会新增独立存档，原档保持不变。删除原档仍保留锚点，删除锚点仍保留已开辟的分支。单档导出不包含整棵树，迁移整棵树请备份整个数据库。

## 备份与恢复
- 每 20 回合自动备份到 data/backups，每档轮换保留 3 份。需要长期保留时，请在冒险书架点「导出」，另存到安全位置。删除冒险后已有备份仍会保留。
- 冒险书架或首次新建页面的「导入备份」会创建独立副本，保留原档和可用回溯历史。仅支持本格式，单文件不超过 64 MiB，累计解压快照不超过 96 MiB。
- JSON 含完整剧情和隐藏信息，请勿公开分享。请只导入可信文件。API 配置、全局预设和全局世界书不随单档迁移，另装的 MOD 需自行保留。
- 回合已结算但归档、推演、风闻或快照未完成时，请先在冒险书架点「补办」。补办可能产生模型费用。推进剧情或编辑世界后，过期待办会失效。
- 在「设置」的模型页面可查看本次启动的最近 200 次调用。只有服务商返回的用量才会展示，未报告的用量不代表 0。
- 已保存的 API Key 不回显。只改模型名可留空保留密钥，修改服务地址时请重新输入或明确清除密钥。

## 存档与生成保护
- 若生成因输出上限、过滤或缺少正常完成标记而中止，原剧情会保留。可调整输出上限、尝试关闭流式输出或更换兼容接口后重试。
- GM 编辑期间若存档发生变化，系统会拒绝过期修改。请先复制想保留的草稿，再重新打开编辑器查看最新状态。
- 切换存档会停止当前叙事显示。已发出的结算可能继续完成，切回后请查看回合状态。

## 正文与行动
- 按 Ctrl+K 或打开「目录」搜索全档正文、行动或 #回合号。每 20 回合一章，点击远期记录可直接翻读。
- 点输入框左侧「行动」查看快捷行动和建议。点文字填入草稿，右箭头直接执行。按 Esc 或点外部收起。Enter 发送，Shift+Enter 换行。
- 回合编号标记每段新正文的起点。自动滚动停在最新回合开头，手动翻页后不会持续追到最后一行。
- 最新回合标题滚出视野后，使用正文下方的「第 N 回合开头」返回首段。

## 像素捏人工坊
- 新建冒险时在「Ⅱ 档案」选择「像素捏人」，确认造型后继续建角。
- 已有角色点右侧头像，进入「重新捏人」，最后选择「保存形象」。GM 编辑中的「编辑形象」也可以更换头像样式。
- 造型随回合快照回溯。全身、原尺寸和头像均可导出 PNG，可选透明背景。新解压的目录不包含私人存档。

## 手账与角色卡
- 点头像打开档案，在「侧栏角色卡」选择自动或原生。只显示已启用且有专属面板的选项。
- 点武魂、魂环或魂骨旁的箭头查看详情。完整状态词条位于「GM 编辑 → 编辑状态词条」。
- 点徽章打开专属手记。顶栏「工具」收纳活世界、世界书和 MOD 管理。回合旁的「•••」提供编辑和回溯等操作。
- 点击场景插画或「行程」追踪任务和查看周边地点。窄屏与沉浸模式通过顶栏最右侧的按钮打开侧页。按 Esc 收起浮层侧页或退出沉浸。

## 人物与世界
- 在右侧 NPC 详情中点击「GM 查看」检查个人认知、证据、关系与日程。修订只影响该人物，日程按游戏内日期计时。
- 同地风闻即时传到，同城分区延迟一天，其他地点延迟三天。风闻是听说的消息，不代表亲眼见证。
- 在「活世界 → 原作节点账本 → 待重推」查看因果变化。指定节点并填写新前提后可提交推演。此操作会记录分歧或取消结果。

## 长篇冒险
- 首屏加载最近 32 条消息。向上翻到顶部可以继续加载，展开日志时读取对应原文。
- 右侧「往事」按回合倒序显示，可搜索标题、人物、地点、日期和 #回合号。书签标记重要事件，笔形按钮可编辑或删除。
- 点「＋ 手记」记录事件，在「未了」跟进承诺。结算可根据正文自动标为已了，编辑时重新勾选「未了」可继续追踪。
- 「世界事实」可选每回合常驻或相关时召回。旧档永久事实默认常驻。改变引用方式只影响往事的叙事注入，世界推演和原有世界线记录独立保留。
- 部分归档事件可展开「逐回合纪要」。更改内容、日期或地点会清除原纪要，避免旧事实再次被引用。标记重要或已了会保留纪要。
- 「全部」底部的「整理手记」可提前归档当前一段。旧档初次打开会自动添加可选字段，无需重建角色。
- 在设置的「模型」中按实际模型设置叙事上下文窗口。默认自动估算并预留输出空间。提示词预览中可以查看召回依据、各层预算与完整发送内容，含 GM 剧透。

## 目录说明
- `一键启动.bat`：Windows 双击一键启动脚本
- `backend/`：FastAPI 后端服务与核心规则引擎
- `web/`：已预构建的生产版前端静态界面
- `data/`：内置三层世界书、武魂库、特殊天赋库与三部曲大小事件年表；首次启动后会自动生成本地存档数据库 `data/game.db`（请勿分享游戏数据库，配置的模型服务会接收请求所需的剧情和身份验证信息）

## 更新与存档
- 升级前关闭游戏，备份原目录的 data/game.db。请在新目录解压，勿覆盖旧目录。带有扩展的存档请先恢复对应版本。若有 -wal 或 -shm 文件，先用 SQLite 在线备份生成一致副本。
- 本版本会自动补充缺少的数据库字段。旧版未保存开场前快照时，首回合仍可阅读和使用下回合纠偏。
- 最近 15 回合支持快照回溯。重生成或当场纠偏成功后会替换目标回合及之后的剧情，请先确认范围。
- 此为本体版，不附带 MOD。个人存档及模型密钥不在发布包中。

## 常见问题
- 提示未找到 Python：请安装 Python 3.10+ 并勾选 `Add python.exe to PATH`。
- 游玩完毕后：直接关闭黑色控制台窗口或在窗口内按 `Ctrl + C` 即可安全停止服务，所有进度已实时写入 `data/game.db`。
"""


def _copy_backend(dst_backend: Path) -> None:
    src_app = PROJECT_ROOT / "backend" / "app"
    dst_app = dst_backend / "app"
    shutil.copytree(
        src_app,
        dst_app,
        ignore=lambda parent,names: [
            n for n in names if n in {"__pycache__",".DS_Store"} or n.endswith((".pyc",".pyo"))
            or (Path(parent)==src_app/"mods" and (Path(parent)/n).is_dir())
        ],
    )
    shutil.copy2(PROJECT_ROOT / "backend" / "pyproject.toml", dst_backend / "pyproject.toml")
    shutil.copy2(PROJECT_ROOT / "backend" / "requirements.txt", dst_backend / "requirements.txt")


def _ensure_frontend_built() -> Path:
    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    print("[Release] Building frontend production bundle...")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    subprocess.run([npm_cmd, "run", "build", "--prefix", str(PROJECT_ROOT / "frontend")], check=True)
    if not (dist_dir / "index.html").is_file():
        raise RuntimeError("frontend/dist/index.html not found after build!")
    return dist_dir


def main() -> None:
    version = VERSION.lstrip("v")
    for relative, marker in [
        ("backend/app/__init__.py", f'__version__ = "{version}"'),
        ("backend/pyproject.toml", f'version = "{version}"'),
        ("一键启动.bat", VERSION),
    ]:
        if marker not in (PROJECT_ROOT / relative).read_text(encoding="utf-8"):
            raise RuntimeError(f"Inconsistent release version in {relative}")
    # This distribution is core-only. Player extensions live outside both source trees.
    for path in (PROJECT_ROOT / "backend/app/mods", PROJECT_ROOT / "frontend/src/mods"):
        if any(f.is_file() and "__pycache__" not in f.parts for f in path.glob("*/**/*")):
            raise RuntimeError("Build the core release from a clean checkout without add-ons.")
    dist_dir = _ensure_frontend_built()

    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    if STAGE_DIR.exists():
        if (any((STAGE_DIR / "data").glob("game.db*")) or (STAGE_DIR / "backend/.venv").exists()
                or (STAGE_DIR / "data/backups").exists() or any((STAGE_DIR / "mods").glob("*")) or (STAGE_DIR / ".mod-state").exists()):
            raise RuntimeError("Existing release has been used for play. Preserve it and choose a fresh staging directory.")
        shutil.rmtree(STAGE_DIR)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    STAGE_DIR.mkdir(parents=True)

    # 1. Copy launcher & release README (normalize launcher to CRLF for cmd.exe safety)
    bat_text = (PROJECT_ROOT / "一键启动.bat").read_text(encoding="utf-8")
    bat_crlf = bat_text.replace("\r\n", "\n").replace("\n", "\r\n")
    (STAGE_DIR / "一键启动.bat").write_bytes(bat_crlf.encode("utf-8"))
    (STAGE_DIR / "README_RELEASE.txt").write_text(README_CONTENT, encoding="utf-8")

    shutil.copy2(PROJECT_ROOT/"MODEL_GUIDE.md", STAGE_DIR/"MODEL_GUIDE.md")

    # 2. Copy clean backend
    _copy_backend(STAGE_DIR / "backend")

    # 3. Copy prebuilt frontend into web/
    shutil.copytree(dist_dir, STAGE_DIR / "web")

    # 4. Copy clean seed data ONLY (strictly exclude private game.db & 349MB douluo_lore.db)
    dst_data = STAGE_DIR / "data"
    dst_data.mkdir(parents=True)
    (STAGE_DIR / "mods").mkdir(parents=True, exist_ok=True)
    for fname in SEED_DATA_FILES:
        src = PROJECT_ROOT / "data" / fname
        if not src.is_file():
            raise FileNotFoundError(f"Missing required seed data file: {src}")
        shutil.copy2(src, dst_data / fname)

    # Safety assertion: ensure no private DB or secrets leaked into staging dir
    for forbidden in ("game.db*", "douluo_lore.db*", ".env", "*.db-wal", "*.db-shm"):
        matches = list(STAGE_DIR.rglob(forbidden))
        if matches:
            raise RuntimeError(f"Forbidden file leaked into release staging: {matches}")

    # 5. Create compressed zip archive with clean top-level folder
    file_count = 0
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(STAGE_DIR.rglob("*")):
            arcname = path.relative_to(RELEASE_DIR).as_posix()
            if path.is_dir():
                # Preserve empty directories like mods/
                if not any(path.iterdir()):
                    zf.writestr(arcname + "/", "")
            else:
                zf.write(path, arcname)
                file_count += 1

    zip_kb = ZIP_PATH.stat().st_size / 1024
    print(f"[Release] Staged folder: {STAGE_DIR}")
    print(f"[Release] Built archive: {ZIP_PATH} ({file_count} files, {zip_kb:.1f} KB)")


if __name__ == "__main__":
    main()
