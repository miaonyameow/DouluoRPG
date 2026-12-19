from test_stability import GameCase


class Core(GameCase):
    def test_without_extensions(self):
        self.assertEqual(self.c.get("/api/mods").json(), [])
        self.assertEqual(self.c.get("/api/spells/search").status_code, 404)
        self.turn()
        self.assertEqual(self.get("state")["character"]["mod_states"], {})


import json
from app.mods import loader
from app.mods.registry import discover_mods


def package(mid, **kw):
    p = loader.root() / mid
    p.mkdir(parents=True, exist_ok=True)
    (p / "manifest.json").write_text(
        json.dumps(dict(id=mid, name=mid, version="1.0.0", **kw)), encoding="utf8"
    )
    return p


class Discovery(GameCase):
    def test_dependency_and_quarantine(self):
        package("z")
        package("a", requires={"z": "1.0.0"})
        package("x", requires={"x": "1.0.0"})
        package("later", min_game="9.0.0")
        p = package("unknown", kind="code")
        (p / "backend").mkdir()
        (p / "backend/mod.py").write_text("raise SystemExit('executed')", encoding="utf8")
        self.assertEqual(list(discover_mods(True)), ["z", "a"])
        self.assertIn("等待信任", loader.current.errors["unknown"])
        self.assertEqual(len(loader.current.errors), 3)
        self.assertEqual(self.post("mods/enable", mod_id="a").status_code, 400)
        for mid in ("z", "a"):
            self.post("mods/enable", mod_id=mid).raise_for_status()
        self.assertEqual(self.post("mods/disable", mod_id="z").status_code, 409)

    def test_runtime_resource_revision(self):
        p = package("book", kind="code")
        (p / "frontend").mkdir()
        js = p / "frontend/index.js"
        js.write_text("export default {id:'book'}")
        digest = loader.digest(p)
        uri = f"/api/extensions/book/{digest}/frontend/index.js"
        loader.scan()
        self.assertEqual(self.c.get(uri).status_code, 404)
        trust = loader.storage() / "trusted" / digest
        trust.parent.mkdir(parents=True)
        trust.touch()
        loader.scan()
        self.assertEqual(self.c.get(uri).text, js.read_text())
        js.write_text("changed")
        self.assertEqual(self.c.get(uri).status_code, 409)
        loader.scan()
        self.assertFalse(self.c.get("/api/mods").json())


class Queries(GameCase):
    def test_package_query(self):
        p = package("atlas", kind="code")
        (p / "backend").mkdir()
        (p / "backend/mod.py").write_text("""from app.mods.base import GameMod
from app.schemas.mod import ModManifest
class Atlas(GameMod):
    manifest = ModManifest(id="atlas", name="atlas")
    def query(self,name,params):
        return [name,params["key"]]
MOD=Atlas()
""")
        rev = loader.digest(p)
        trust = loader.storage() / "trusted" / rev
        trust.parent.mkdir(parents=True)
        trust.touch()
        loader.scan()
        url = f"/api/extensions/atlas/{rev}/query/lookup"
        self.assertEqual(self.c.get(url + "?key=2").json(), ["lookup", "2"])
        self.assertEqual(self.c.get(url).status_code, 409)
        self.assertEqual(self.c.get(url.replace(rev, "old")).status_code, 404)


class Story(GameCase):
    def test_content(self):
        from app.db import db_session, PROJECT_ROOT
        import shutil

        shutil.copytree(PROJECT_ROOT / "examples/ferry", loader.root() / "ferry")
        loader.scan()
        self.create(enabled_mods=["ferry"])
        self.post("mods/disable", mod_id="ferry").raise_for_status()
        self.post("mods/enable", mod_id="ferry").raise_for_status()
        hero = self.get("state")
        self.assertIn("芦笙", str(hero["npcs"]))
        self.assertEqual(str(hero["character"]["categorized_inventory"]["tokens"]).count("旧铜哨"), 1)
        self.assertIn("渡鸦", str(self.c.get("/api/mods").json()))
        with db_session() as c:
            for table, title in [("world_events", "春汛封渡"), ("worldbook_entries", "旧渡口")]:
                self.assertEqual(
                    c.execute(
                        "SELECT count(*) FROM " + table + " WHERE save_id=? AND title=?",
                        (self.sid, title),
                    ).fetchone()[0],
                    1,
                )


class Alchemy(GameCase):
    def test_real_cost_and_replay(self):
        from app.db import PROJECT_ROOT
        from unittest.mock import patch
        import shutil

        shutil.copytree(PROJECT_ROOT / "examples/kiln", loader.root() / "kiln")
        loader.scan()
        self.create(enabled_mods=["kiln"])

        def act(i):
            return self.post("mods/kiln/action", action="brew", payload=dict(seq=i))

        with patch("app.services.dice.die", return_value=20):
            act(0).raise_for_status()
            self.assertEqual(act(0).status_code, 409)
        with patch("app.services.dice.die", return_value=1):
            act(1).raise_for_status()
            act(2).raise_for_status()
            self.assertEqual(act(3).status_code, 400)
        st = self.get("state")["character"]
        self.assertEqual(st["mod_states"]["kiln"]["practice"], 6)
        self.assertEqual(st["categorized_inventory"]["consumables"][0]["name"], "清心散")
        self.turn()


def archive(mid="test", **extras):
    from io import BytesIO
    import zipfile

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps(dict(id=mid, name=mid)))
        for name, data in extras.items():
            z.writestr(name, data)
    return buf.getvalue()


class Installer(GameCase):
    def manage(self, op, raw=b"", **kw):
        return self.c.post(
            "/api/extensions/" + op, headers={"X-Douluo": "manage"}, content=raw, params=kw
        )

    def test_install_reject_and_uninstall(self):
        self.assertEqual(self.c.post("/api/extensions/scan").status_code, 403)
        for path in ["../escape", "C:/root", "backend/__pycache__/x.pyc", "x:x", "CON"]:
            self.assertEqual(self.manage("preview", archive(**{path: "bad"})).status_code, 422)
        raw = archive()
        rev = self.manage("preview", raw).json()["revision"]
        self.manage("install", raw, revision=rev).raise_for_status()
        bad = archive(**{"content.json": "{"})
        digest = self.manage("preview", bad).json()["revision"]
        self.assertEqual(self.manage("install", bad, revision=digest).status_code, 422)
        self.assertEqual(loader.current.active["test"].manifest.revision, rev)
        self.manage("uninstall", mid="test", revision=rev).raise_for_status()
        self.assertFalse(loader.current.active)


class Recovery(GameCase):
    def test_missing_read_only_restore_and_fork(self):
        from app.services.save_archive import export_save

        p = package("bird", default_state={"age": 5})
        loader.scan()
        self.create(enabled_mods=["bird"])
        self.turn()
        first = export_save(self.sid)
        hidden = p.with_name(".bird")
        p.rename(hidden)
        loader.scan()
        self.assertTrue(self.get("state")["save"]["required_mods"][0]["error"])
        self.assertEqual(self.post("turn/stream", content="走").status_code, 409)
        copy = self.c.post(f"/api/campaigns/{self.sid}/core-copy")
        self.assertEqual(copy.status_code, 201, copy.text[:220])
        state = self.c.get(f"/api/saves/{copy.json()['id']}/state").json()
        self.assertFalse(state["save"]["enabled_mods"])
        self.assertFalse(state["character"]["mod_states"])
        self.assertEqual(export_save(self.sid), first)
        hidden.rename(p)
        loader.scan()
        self.assertEqual(self.get("state")["character"]["mod_states"]["bird"]["age"], 5)
        self.turn()
        self.assertEqual(self.post("mods/bird/forget?confirm=bird").status_code, 409)
        self.post("mods/disable", mod_id="bird").raise_for_status()
        self.post("mods/bird/forget?confirm=bird").raise_for_status()
        self.assertNotIn("bird", self.get("state")["character"]["mod_states"])


class Upgrade(GameCase):
    manage = Installer.manage

    def test_external_python_bad_update(self):
        from io import BytesIO
        import zipfile

        def upload(code, version):
            buf = BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr(
                    "manifest.json", json.dumps(dict(kind="code", name="sun", id="sun", version=version))
                )
                z.writestr("backend/mod.py", code)
            data = buf.getvalue()
            rev = self.manage("preview", data).json()["revision"]
            self.assertEqual(self.manage("install", data, revision=rev).status_code, 403)
            return self.manage("install", data, revision=rev, consent=rev)

        upload(
            "from app.mods.base import GameMod\nfrom app.schemas.mod import ModManifest\nMOD=GameMod()\nMOD.manifest=ModManifest(id='sun',name='sun')",
            "1.0.0",
        ).raise_for_status()
        self.assertEqual(upload("raise RuntimeError('bad')", "1.1.0").status_code, 422)
        self.assertEqual(loader.current.active["sun"].manifest.version, "1.0.0")


class RelativeImports(GameCase):
    def test_reinstall_reloads_helpers(self):
        import shutil

        p = package("port", kind="code")
        (p / "backend").mkdir()
        (p / "backend/mod.py").write_text("""from app.mods.base import GameMod
from app.schemas.mod import ModManifest
from .helper import value
MOD=GameMod()
MOD.manifest=ModManifest(id='port',name=value)
""")
        file = p / "backend/helper.py"
        file.write_text("value='boat'")
        key = loader.storage() / "trusted" / loader.digest(p)
        key.parent.mkdir(parents=True)
        key.touch()
        loader.scan()
        self.assertEqual(loader.current.active["port"].manifest.name, "boat")
        loader.current.active["port"].manifest.name = "edited"
        p.rename(p.with_name(".tmp"))
        loader.scan()
        p.with_name(".tmp").rename(p)
        loader.scan()
        self.assertEqual(loader.current.active["port"].manifest.name, "boat")


class ReleaseChecks(GameCase):
    manage = Installer.manage

    def test_revert_update_and_repeated_uninstall(self):
        for raw in [archive(), archive(**{"prompts.md": "hello"})]:
            rev = self.manage("preview", raw).json()["revision"]
            self.manage("install", raw, revision=rev).raise_for_status()
        self.assertEqual(loader.current.active["test"].book.prompt, "hello")
        self.manage("revert", mid="test", revision=rev).raise_for_status()
        self.assertEqual(loader.current.active["test"].book.prompt, "")
        for i in range(2):
            rev = self.manage("preview", archive()).json()["revision"]
            self.manage("install", archive(), revision=rev).raise_for_status()
            self.manage("uninstall", mid="test", revision=rev).raise_for_status()
        self.assertEqual(len(list((loader.storage() / "removed").iterdir())), 2)
        self.assertEqual(self.manage("preview", archive("con")).status_code, 422)

    def test_migration_exception_preserves_original(self):
        from unittest.mock import patch
        from app.services.save_archive import export_save

        package("bridge")
        loader.scan()
        self.create(enabled_mods=["bridge"])
        before = export_save(self.sid)
        obj = loader.current.active["bridge"]
        obj.manifest.state_version = 2
        with patch.object(obj, "migrate_state", side_effect=ValueError("bad")):
            self.assertIn("迁移失败", self.get("state")["save"]["required_mods"][0]["error"])
            self.assertEqual(self.post("turn/stream", content="出发").status_code, 409)
            self.assertEqual(before, export_save(self.sid))
        self.turn()
        self.assertEqual(self.get("state")["character"]["mod_states"]["bridge"]["_schema_version"], 2)
