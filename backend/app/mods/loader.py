"""Discover external packages. Reading a manifest never imports unapproved code."""

import importlib.abc, importlib.util
import os, re, json, sys, hashlib, threading, types
from pathlib import Path
from dataclasses import dataclass, field
from app import __version__
from app.db import PROJECT_ROOT
from app.mods.base import GameMod
from app.schemas.mod import ModManifest

ID = re.compile(r"[a-z][a-z0-9_]{0,63}")
lock = threading.RLock()


def root():
    return Path(os.environ.get("DOULUO_MODS_DIR", PROJECT_ROOT / "mods")).resolve()


def storage():
    return root().parent / (".mod-state" if root().name == "mods" else "." + root().name + "-state")


def version(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", v):
        raise ValueError("版本应为 x.y.z")
    return tuple(map(int, v.split(".")))


def digest(folder):
    h = hashlib.sha256()
    size = 0
    for f in sorted(folder.rglob("*")):
        if (
            f.is_symlink()
            or getattr(f, "is_junction", lambda: False)()
            or not f.resolve().is_relative_to(folder.resolve())
        ):
            raise ValueError("不支持链接")
        if f.is_dir():
            continue
        name = f.relative_to(folder).as_posix()
        if "__pycache__" in name.split("/"):
            continue
        size += f.stat().st_size
        if size > 64 * 1024**2:
            raise ValueError("扩展大于 64 MiB")
        h.update(name.encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


@dataclass
class Package:
    path: Path
    manifest: ModManifest
    revision: str
    kind: str
    requires: dict
    ui: bool
    css: bool
    trusted: bool = False
    error: str = ""
    instance: GameMod | None = None


def inspect(path):
    if (
        re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)", path.name)
        or path.is_symlink()
        or getattr(path, "is_junction", lambda: False)()
        or not ID.fullmatch(path.name)
    ):
        raise ValueError("扩展目录名称无效")
    revision = digest(path)
    raw = json.loads((path / "manifest.json").read_text("utf-8-sig"))
    m = ModManifest.model_validate(raw)
    if m.id != path.name:
        raise ValueError("目录名和 id 不一致")
    version(m.version)
    if raw.get("api", 1) != 1:
        raise ValueError("SDK 版本不兼容")
    if (
        not version(raw.get("min_game", "0.4.0"))
        <= version(__version__)
        <= version(raw.get("max_game", "999.0.0"))
    ):
        raise ValueError("游戏版本不兼容")
    req = raw.get("requires", {})
    if not isinstance(req, dict) or any(not ID.fullmatch(k) or not version(v) for k, v in req.items()):
        raise ValueError("依赖格式错误")
    ui = (path / "frontend/index.js").is_file()
    css = (path / "frontend/style.css").is_file()
    py = (path / "backend/mod.py").is_file()
    kind = raw.get("kind", "content")
    if kind not in {"content", "rules", "code"} or (ui or css or py) and kind != "code":
        raise ValueError("可执行扩展必须声明 kind=code")
    return Package(
        path,
        m,
        revision,
        kind,
        req,
        ui,
        css,
        kind != "code" or (storage() / "trusted" / revision).is_file(),
    )


class PackageSource(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Load relative helpers directly from source, never a stale or untrusted bytecode cache."""

    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith("_douluo_") or not path:
            return None
        stem = Path(path[0]) / fullname.rsplit(".", 1)[-1]
        source = stem / "__init__.py" if stem.is_dir() else stem.with_suffix(".py")
        if not source.is_file():
            raise ModuleNotFoundError(fullname)
        return importlib.util.spec_from_file_location(fullname, source, loader=self)

    def exec_module(self, module):
        path = Path(module.__file__)
        exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)


sys.meta_path.insert(0, PackageSource())


def instantiate(p):
    if not (p.path / "backend/mod.py").is_file():
        from app.mods.content import StoryPack

        if p.kind == "rules":
            from app.mods.rules import RulePack

            return RulePack(p)
        return StoryPack(p)
    # Versioned module names keep concurrent imports and relative imports separate.
    folder = p.path / "backend"
    name = "_douluo_" + p.revision
    for key in tuple(sys.modules):
        if key.startswith(name + "."):
            sys.modules.pop(key, None)
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(folder)]
    sys.modules[name] = pkg
    mod = types.ModuleType(name + ".mod")
    mod.__package__ = name
    mod.__file__ = str(folder / "mod.py")
    sys.modules[mod.__name__] = mod
    exec(compile(Path(mod.__file__).read_bytes(), mod.__file__, "exec"), mod.__dict__)
    obj = getattr(mod, "MOD", None) or mod.get_mod()
    if not isinstance(obj, GameMod) or (obj.manifest.id, obj.manifest.version) != (
        p.manifest.id,
        p.manifest.version,
    ):
        raise ValueError("入口与清单不一致")
    return obj


@dataclass
class Catalog:
    packages: dict = field(default_factory=dict)
    errors: dict = field(default_factory=dict)
    active: dict = field(default_factory=dict)


current = Catalog()


def scan():
    global current
    with lock:
        c = Catalog()
        base = root()
        for d in sorted(base.iterdir()) if base.is_dir() else []:
            if d.name.startswith(".") or not d.is_dir():
                continue
            try:
                c.packages[d.name] = inspect(d)
            except Exception as exc:
                c.errors[d.name] = str(exc)[:240]

        def visit(mid, chain):
            if mid in c.active:
                return
            if mid in c.errors:
                raise ValueError("依赖不可用 " + mid)
            p = c.packages.get(mid)
            if not p:
                raise ValueError("缺少依赖 " + mid)
            if mid in chain:
                raise ValueError("循环依赖 " + mid)
            if not p.trusted:
                raise ValueError("等待信任确认 " + mid)
            for key, v in sorted(p.requires.items()):
                visit(key, chain + [mid])
                if version(c.active[key].manifest.version) < version(v):
                    raise ValueError(f"需要 {key} ≥ {v}")
            old = current.packages.get(mid)
            obj = (
                old.instance
                if old and old.revision == p.revision and old.path == p.path and old.instance
                else instantiate(p)
            )
            if obj.manifest.state_version != p.manifest.state_version:
                raise ValueError("状态版本与清单不一致")
            obj.manifest = obj.manifest.model_copy(
                update=dict(requires=p.requires, revision=p.revision, kind=p.kind, ui=p.ui, css=p.css)
            )
            p.instance = obj
            c.active[mid] = obj

        for mid in c.packages:
            try:
                visit(mid, [])
            except (Exception, SystemExit) as exc:
                c.errors[mid] = str(exc)[:240] or type(exc).__name__
        from app.mods.registry import legacy_mod_facts

        legacy_mod_facts.cache_clear()
        keep = {"_douluo_" + p.revision for p in c.packages.values() if p.instance}
        for name in tuple(sys.modules):
            if name.startswith("_douluo_") and name.split(".")[0] not in keep:
                sys.modules.pop(name, None)
        current = c
        return c
