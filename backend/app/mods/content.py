"""Non-executable additions to the world, distributed as data."""

from copy import deepcopy
import json
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.mod import ModNpcItem, ModWorldbookEntry, ModHemItem, ModPromptInjection
from app.schemas.character import CategorizedInventory, SpecialTalentItem, MartialSoul
from app.mods.base import GameMod


class Event(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,50}$")
    title: str = Field(min_length=1, max_length=110)
    year: int = Field(ge=1, le=99999)
    month: int = Field(default=1, ge=1, le=12)
    location: str = ""
    outcome: str


class Origin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    name: str | None = None
    gender: str | None = None
    age: str | None = None
    appearance: str | None = None
    personality: str | None = None
    background: str | None = None


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid")
    worldbook: list[ModWorldbookEntry] = []
    npcs: list[ModNpcItem] = []
    memories: list[ModHemItem] = []
    events: list[Event] = []
    items: CategorizedInventory = CategorizedInventory()
    talents: list[SpecialTalentItem] = []
    souls: list[MartialSoul] = Field(default_factory=list, max_length=32)
    origins: list[Origin] = []
    prompt: str = Field(default="", max_length=12000)


class StoryPack(GameMod):
    def __init__(self, p):
        raw = {}
        path = p.path / "content.json"
        if path.is_file():
            raw = json.loads(path.read_text("utf-8-sig"))
        for key in Content.model_fields:
            f = p.path / ("prompts.md" if key == "prompt" else key + ".json")
            if f.is_file():
                if key in raw:
                    raise ValueError("重复内容 " + key)
                data = f.read_text("utf-8-sig")
                raw[key] = data if key == "prompt" else json.loads(data)
        c = self.book = Content.model_validate(raw)
        self.manifest = p.manifest.model_copy(
            update={
                "has_special_ui": False,
                "options": dict(
                    souls=[s.model_dump() for s in c.souls],
                    origins=[o.model_dump(exclude_none=True) for o in c.origins],
                ),
            }
        )
        self.pregame_guidance = c.prompt

    def initial_worldbook_entries(self, era):
        return self.book.worldbook

    def initial_npcs(self, era):
        return self.book.npcs

    def initial_hems(self, era):
        return self.book.memories

    def on_enable(self, character, state, era):
        if self.manifest.era_scope and era not in self.manifest.era_scope:
            raise ValueError("当前时代不适用")
        st = self.normalize_state(state, character)
        if not st.get("_granted"):
            for k in CategorizedInventory.model_fields:
                bag = getattr(character.categorized_inventory, k)
                for item in getattr(self.book.items, k):
                    if not any(x.name == item.name for x in bag):
                        bag.append(deepcopy(item))
            for t in self.book.talents:
                if not any(x.name == t.name for x in character.special_talents):
                    character.special_talents.append(deepcopy(t))
            st["_granted"] = True
        return character, st, []

    def on_save_db_seed(self, conn, *, save_id, era, state):
        for e in self.book.events:
            key = f"mod_{self.manifest.id}_{e.key}"
            conn.execute(
                """INSERT INTO world_events(save_id,era,event_key,title,scheduled_time,event_year,event_month,location,canon_outcome)
               SELECT ?,?,?,?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM world_events WHERE save_id=? AND event_key=?)""",
                (
                    save_id,
                    era,
                    key,
                    e.title,
                    f"斗罗历{e.year}年{e.month}月",
                    e.year,
                    e.month,
                    e.location,
                    e.outcome,
                    save_id,
                    key,
                ),
            )

    def build_prompt_injection(self, character, state, context):
        return ModPromptInjection(l3_lore=[self.book.prompt] if self.book.prompt else [])
