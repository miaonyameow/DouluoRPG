"""Bounded ZIP staging, explicit executable trust and reversible directory swaps."""

from io import BytesIO
import json, os, shutil, tempfile, zipfile, re, stat, uuid
from pathlib import Path
from fastapi import HTTPException
from app.mods import loader

LIMIT = 32 * 1024**2


def stage(raw, stage_dir):
    if len(raw) > LIMIT:
        raise ValueError("压缩包上限 32 MiB")
    with zipfile.ZipFile(BytesIO(raw)) as z:
        entries = z.infolist()
        if len(entries) > 600 or sum(i.file_size for i in entries) > 2 * LIMIT:
            raise ValueError("包过大或文件过多")
        names = set()
        for i in entries:
            parts = i.filename.rstrip("/").split("/")
            if (
                len(parts) > 12
                or len(i.filename) > 200
                or any(
                    not k
                    or k.startswith(".")
                    or k.endswith((" ", "."))
                    or re.search(r'[<>:"|?*\\\x00-\x1f]', k)
                    or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", k)
                    or k == "__pycache__"
                    for k in parts
                )
                or i.filename.lower().endswith((".pyo", ".pyc"))
                or stat.S_ISLNK(i.external_attr >> 16)
                or i.filename.casefold() in names
            ):
                raise ValueError("文件名、链接或重复条目不受支持")
            names.add(i.filename.casefold())
            if i.is_dir():
                continue
            f = stage_dir.joinpath(*parts)
            if not f.resolve().is_relative_to(stage_dir.resolve()):
                raise ValueError("路径无效")
            f.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as source, f.open("xb") as out:
                shutil.copyfileobj(source, out)
    candidates = list(stage_dir.rglob("manifest.json"))
    if len(candidates) != 1:
        raise ValueError("应恰有一个 manifest.json")
    file = candidates[0]
    mid = json.loads(file.read_text("utf-8-sig"))["id"]
    if not loader.ID.fullmatch(mid):
        raise ValueError("标识符不合法")
    if file.parent == stage_dir:
        new = stage_dir.parent / mid
        stage_dir.rename(new)
    else:
        new = file.parent
        if new.parent != stage_dir or len(list(stage_dir.iterdir())) != 1:
            raise ValueError("请只打包单一扩展目录")
    return loader.inspect(new)


def previous(mid):
    return loader.storage() / "previous" / mid


def remember(folder, mid, rev):
    # A verified duplicate stays in staging and is discarded by its owner.
    trash = loader.storage() / "removed"
    trash.mkdir(parents=True, exist_ok=True)
    target = trash / (mid + "-" + rev)
    if target.exists():
        if not target.is_symlink() and loader.digest(target) == rev:
            return
        target = trash / (mid + "-" + uuid.uuid4().hex)
    folder.rename(target)


def summary(p):
    m = p.manifest
    return dict(
        id=m.id,
        name=m.name,
        version=m.version,
        author=m.author,
        kind=p.kind,
        revision=p.revision,
        trusted=p.trusted,
        requires=p.requires,
        conflicts=m.conflicts_with,
        installed=(loader.root() / m.id).exists(),
        cover=(p.path / "cover.png").is_file(),
        can_revert=previous(m.id).is_dir(),
    )


def inventory():
    c = loader.current
    return dict(
        packages=[summary(p) for p in c.packages.values()], errors=c.errors, order=list(c.active)
    )


def approve(p, consent):
    if not p.trusted:
        if consent != p.revision:
            raise HTTPException(403, "此扩展可执行本机代码，需确认信任当前版本")
        key = loader.storage() / "trusted" / p.revision
        key.parent.mkdir(exist_ok=True, parents=True)
        key.touch()


def install(raw, preview=False, expected="", consent=""):
    base = loader.root()
    base.mkdir(exist_ok=True, parents=True)
    with loader.lock, tempfile.TemporaryDirectory(dir=base, prefix=".stage-") as tmp:
        p = stage(raw, Path(tmp) / ".files")
        if preview:
            return summary(p)
        if expected != p.revision:
            raise HTTPException(409, "请先预览并确认当前文件")
        mid = p.manifest.id
        dest = base / mid
        backup = Path(tmp) / ".old"
        before = set(loader.current.active)
        if dest.exists():
            if not dest.is_dir() or dest.is_symlink() or not (dest / "manifest.json").is_file():
                raise ValueError("目标目录不可替换")
            old = loader.current.packages.get(mid)
            if not old or old.revision != loader.digest(dest):
                raise ValueError("安装目录已变化或损坏，请先扫描或手动移出")
            if old and (
                loader.version(p.manifest.version) < loader.version(old.manifest.version)
                or p.manifest.state_version < old.manifest.state_version
            ):
                raise ValueError("不允许覆盖安装更低版本")
        approve(p, consent)
        if dest.exists():
            dest.rename(backup)
        try:
            p.path.rename(dest)
            c = loader.scan()
            failed = (before | {mid}) - set(c.active)
            if failed:
                raise ValueError("安装未生效，已回滚 · " + str(c.errors.get(mid) or sorted(failed)))
            if backup.exists() and old.revision != p.revision:
                last = previous(mid)
                last.parent.mkdir(exist_ok=True, parents=True)
                if last.exists():
                    last.rename(Path(tmp) / ".older")
                backup.rename(last)
        except BaseException:
            if dest.exists():
                dest.rename(Path(tmp) / ".failed")
            if backup.exists():
                backup.rename(dest)
            loader.scan()
            raise
        return inventory()


def change(mid, op, revision):
    with loader.lock:
        p = loader.current.packages.get(mid)
        if not p or loader.digest(p.path) != revision or p.revision != revision:
            raise HTTPException(409, "扩展已变化，请重新扫描")
        if op == "trust":
            approve(p, revision)
        elif op == "uninstall":
            users = [
                q.manifest.name
                for q in loader.current.packages.values()
                if mid in q.requires and q.instance
            ]
            if users:
                raise ValueError("仍被依赖 · " + "、".join(users))
            # Keep a recoverable copy outside discovery. A save never travels with the executable.
            if previous(mid).exists():
                prior = previous(mid)
                oldrev = loader.digest(prior)
                with tempfile.TemporaryDirectory(dir=loader.root(), prefix=".prior-") as tmp:
                    remember(prior, mid, oldrev)
                    if prior.exists():
                        prior.rename(Path(tmp) / mid)
            with tempfile.TemporaryDirectory(dir=loader.root(), prefix=".remove-") as tmp:
                folder = Path(tmp) / mid
                p.path.rename(folder)
                try:
                    remember(folder, mid, revision)
                except BaseException:
                    folder.rename(p.path)
                    raise
        elif op == "revert":
            last = previous(mid)
            if not last.is_dir() or not loader.inspect(last).trusted:
                raise ValueError("没有可恢复的已确认版本")
            before = set(loader.current.active)
            with tempfile.TemporaryDirectory(dir=loader.root(), prefix=".restore-") as tmp:
                backup = Path(tmp) / mid
                p.path.rename(backup)
                try:
                    last.rename(p.path)
                    if (before | {mid}) - set(loader.scan().active):
                        raise ValueError("旧版与当前依赖不兼容")
                    remember(backup, mid, revision)
                except BaseException:
                    if p.path.exists():
                        p.path.rename(last)
                    backup.rename(p.path)
                    loader.scan()
                    raise
        else:
            raise ValueError("未知操作")
        loader.scan()
        return inventory()
