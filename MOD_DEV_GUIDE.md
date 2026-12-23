# 斗罗手记扩展制作与迁移指南

适用于 v0.5.9，接口版本为 1。游戏在启动、安装、卸载和手动扫描时更新清单。普通玩家使用预编译的 Windows 本体即可，不需要运行构建命令。

## 从一个小扩展开始

在游戏目录创建 `mods/lantern/manifest.json`，用 UTF-8 保存下面的内容。

```json
{
  "api": 1, "kind": "content", "id": "lantern", "version": "1.0.0",
  "name": "渡口灯火", "author": "渡灯人", "category": "world_rule",
  "category_label": "世界规则", "min_game": "0.5.9",
  "description": "在渡口遇到一位掌灯人。"
}
```

在旁边创建 `content.json`。

```json
{
  "npcs": [{"name":"白芷","identity":"掌灯人","affinity":4}],
  "items": {"tokens":[{"name":"纸灯","origin":"渡口"}]},
  "worldbook": [{"title":"渡灯","keywords":["纸灯"],"content":"灯亮时才有夜渡。"}],
  "origins": [{"title":"守灯人","background":"从小守在渡口。"}],
  "prompt": "白芷记得每一个曾替她守夜的人。"
}
```

在「工具 → 管理 MOD」重新扫描。建档时选中扩展，在建卡的武魂步骤选用身世。进入游戏检查背包与人物。可在管理器停用并重新启用，初始赠品不会因此重复发放。可直接压缩整个 lantern 文件夹分发。压缩包只放一个扩展，也支持将清单放在压缩包根。

## 目录、依赖与信任

- 目录名与 `id` 一致，使用小写英文字母开头，后接小写字母、数字或下划线，总长至多 64。版本号为三段整数。可在根目录放一张不超过 1 MiB 的 `cover.png`。
- `min_game` 和 `max_game` 是包含端点的本体版本范围。用 `"requires":{"lantern":"1.0.0"}` 声明最低依赖版本，先安装并启用前置项。依赖循环、版本过低或缺失会显示提示。按相反顺序停用或卸载。
- `conflicts_with` 指定不能同时启用的 ID 数组。`soft_conflicts_with` 给出提醒，用 `conflict_notes` 按 ID 说明原因。`era_scope` 指定适用时代，例如 `["douluo_2"]`。完整字段见 [清单模型](backend/app/schemas/mod.py)。
- 限制为 ZIP 32 MiB、解压后 64 MiB、最多 600 条目。不支持链接、隐藏路径、缓存字节码和 Windows 保留名。安装器会对预览和安装内容做摘要校验。
- 含 Python、界面模块或样式入口的包必须声明 `"kind":"code"`。只在确认作者与来源后授权。信任与内容摘要绑定，摘要不证明作者身份。包一旦获准，**载入时就可以运行代码**。取消存档启用只会停止参与该档玩法。代码没有进程或浏览器沙箱，可能读取文件、密钥及存档。即使是纯内容包，也应审阅它注入模型的文字。
- 本机运行单个服务进程，默认扩展根目录是 `mods/`，可通过环境变量 `DOULUO_MODS_DIR` 改到专用目录。安装操作在写入、结算或串流期间会被拒绝。切勿手工覆盖正在使用的目录。多开页面时其他标签页须刷新。已经运行的第三方脚本自行建立的定时器、监听或后台任务需由作者清理，必要时重启服务并刷新页面。

## 三种制作方式

| 类型 | 文件 | 可运行示例 |
| --- | --- | --- |
| 内容 | 清单加内容 JSON | [渡口旧约](examples/ferry/content.json) |
| 规则 | 内容文件加 `rules.json` | [山中丹房](examples/kiln/rules.json) |
| 代码 | `backend/mod.py` 或 `frontend/index.js`，按需提供样式和数据 | [日晷](examples/sundial/src/index.tsx) |

### 内容与规则

内容可以集中在 `content.json`，也可按键分为 `worldbook.json`、`npcs.json`、`memories.json`、`events.json`、`items.json`、`talents.json`、`souls.json`、`origins.json` 和 `prompts.md`。同一字段只能出现一次。详见 [内容模型](backend/app/mods/content.py)。

规则包声明 `resources` 和 `actions`。资源有 `name`、`max`、`default` 和按游戏日恢复的 `per_day`。动作通过 `cost` 和 `materials` 消耗资源与消耗品。程序用 `stat` 属性和 `dc` 难度掷 D20，`edge` 为 -1、0、1 时分别代表劣势、普通、优势。结果按 `success` 或 `failure` 增加资源，成功还发放 `award` 消耗品。缺少材料时拒绝操作，失败会实际消耗材料。规则不执行表达式。详见 [规则模型](backend/app/mods/rules.py)。

### 代码与界面

后端入口导出 [GameMod](backend/app/mods/base.py) 实例 `MOD` 或零参函数 `get_mod()`。对象清单和外部清单的 ID、版本与状态版本要一致。用包内相对导入加载辅助模块。数据用 `Path(__file__).resolve().parents[1] / "data"` 定位，安装目录只放静态内容。存档状态写入角色的 `mod_states[id]`。最小后端入口如下，外部清单需把 kind 改为 code。

```python
from pathlib import Path
from app.mods.base import GameMod
from app.schemas.mod import ModManifest

class Lamp(GameMod):
    manifest = ModManifest.model_validate_json(
        (Path(__file__).resolve().parents[1] / "manifest.json").read_bytes()
    )

    def query(self, name, params):
        if name == "lights":
            return {"colors": ["青", "白"]}
        raise ValueError("未知查询")

MOD = Lamp()
```

- 前端可直接提供 ES 模块 `frontend/index.js`，默认导出定义对象或接收 host 并同步返回定义的函数。使用宿主的 React。host 提供 React、createPortal、records、manifest、apiVersion 及 query。上例用 `await host.query("lights")` 读取包内数据。查询约定只读，禁止用查询修改存档。
- 也可在 `src/index.tsx` 编写组件，导出定义对象，使用 `import { query } from "@douluo/sdk"`。编译脚本将 SDK 和 React 引用连接到宿主。样式写入 `src/style.css`，使用扩展专属选择器。样式在本机载入后就会影响页面，避免全局重置。
- [界面接口](frontend/src/mods/types.ts) 提供建卡、武魂绑定、角色档案、手记、专属弹窗，及 action、growth、world、battle、people、settings 六处插槽。使用传入的 onRunAction 提交动作，用 onInsertInput 填入输入框。组件卸载时应释放监听器与定时器。
- 旧式内置 MOD 需迁移到独立文件夹，更新入口、相对导入和资源定位，把界面改为独立模块。将原来对特定 MOD 的判定移入 GameMod 的对应钩子。旧安装目录不能直接复制到本体源码中。

## 更新和存档

覆盖安装同一 ID 时会拒绝降版。后端载入失败会恢复原目录。管理器发现新界面模块加载失败且存在可恢复版本时会尝试回退。成功更新后也可在安装列表恢复上一版。此操作只替换文件，无法回退存档或第三方代码已经产生的副作用。运行中的渲染异常由错误边界提示，作者应自行处理事件和异步异常。

状态结构变更时增加 `state_version`，实现纯函数 `migrate_state(state, from_version)`。旧格式标记为 0。读取时在副本上迁移，正常保存时写回，迁移可能重复执行，请勿发放物品或写文件。保留 `_schema_version` 和 `_package_version` 给宿主使用。

卸载文件后保留存档和本机恢复材料。默认的 `.mod-state/` 保存信任摘要、上一版及已移除的扩展。恢复原版可重新安装自己的 ZIP。只读档可以创建本体副本，原档保留。清理停用数据需两次确认，作用范围是当前角色，人物、剧情、旧快照等已写入内容不会逆转。迁移游戏目录时先备份 data、mods 和 ZIP，避免分发私人存档及授权记录。

## 构建与验收

在仓库根目录按 [README](README.md) 安装开发依赖。以下命令编译示例界面、打出三个独立 ZIP、构建本体，并从临时目录执行 100 次安装、启用、停用、卸载循环。纯数据创作者可跳过界面编译。测试脚本自动确认传入的代码包，只能对自己审阅过的包运行。

```powershell
node scripts/build_mod.mjs examples/sundial
$python = "backend/.venv/Scripts/python.exe"
& $python -B scripts/package_mod.py examples/ferry examples/kiln examples/sundial
& $python -B scripts/build_release.py
$packs = Get-ChildItem release/extensions/*.zip | ForEach-Object FullName
& $python -B scripts/soak_mods.py release/DouluoRPG-v0.5.9-core-win.zip @packs
```

打包工具跳过 src、node_modules 和缓存，但不会替作者识别全部隐私文件。分发前逐项检查 ZIP，确认没有私人数据库、凭据或其他人的素材。
