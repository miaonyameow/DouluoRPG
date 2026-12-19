"""Build a single distributable extension from a manifest directory. Does not import its code."""

import argparse, zipfile, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.mods import loader
from app.mods.install import LIMIT, stage
from tempfile import TemporaryDirectory


def pack(folder, out):
    p = loader.inspect(folder)
    if p.kind != "code":
        loader.instantiate(p)
    out.mkdir(parents=True, exist_ok=True)
    target = out / (p.manifest.id + "-v" + p.manifest.version + ".zip")
    if out.resolve().is_relative_to(folder.resolve()):
        raise ValueError("输出目录不能包含在扩展中")
    with TemporaryDirectory(dir=out) as tmp:
        archive = Path(tmp) / "bundle.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(folder.rglob("*")):
                if not f.is_file():
                    continue
                rel = f.relative_to(folder)
                if any(
                    k.startswith(".") or k in ("node_modules", "__pycache__", "src") for k in rel.parts
                ):
                    continue
                if f.suffix.lower() in (".pem", ".key", ".pyc") or f.name in (
                    "game.db",
                    "douluo_lore.db",
                ):
                    raise ValueError("个人文件不能打包")
                z.write(f, p.manifest.id + "/" + rel.as_posix())
        if archive.stat().st_size > LIMIT:
            raise ValueError("压缩包过大")
        stage(archive.read_bytes(), Path(tmp) / ".verify")
        archive.replace(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("packages", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=ROOT / "release" / "extensions")
    args = parser.parse_args()
    for folder in args.packages:
        print(pack(folder.resolve(), args.out))
