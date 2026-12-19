"""Bounded rule declarations. No expression evaluation or dynamic code."""

import json
from typing import Annotated, Literal
from pydantic import BaseModel, Field, ConfigDict
from app.mods.content import StoryPack
from app.services import dice
from app.schemas.character import ConsumableItem
from app.schemas.mod import ModPromptInjection


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Amount = Annotated[int, Field(ge=1, le=10000)]


class Resource(Strict):
    name: str
    max: Amount
    default: int = Field(default=0, ge=0)
    per_day: int = Field(default=0, ge=0, le=100)


class Action(Strict):
    name: str
    stat: str = "悟性"
    dc: int = Field(default=12, ge=5, le=30)
    edge: Literal[-1, 0, 1] = 0
    cost: dict[Key, Amount] = {}
    materials: dict[str, Amount] = {}
    success: dict[Key, Amount] = {}
    failure: dict[Key, Amount] = {}
    award: dict[str, Amount] = {}


class Rules(Strict):
    resources: dict[Key, Resource]
    actions: dict[Key, Action]


class RulePack(StoryPack):
    def __init__(self, p):
        super().__init__(p)
        self.rules = Rules.model_validate_json((p.path / "rules.json").read_bytes())
        for r in self.rules.resources.values():
            if r.default > r.max:
                raise ValueError("初始资源超出上限")
        for a in self.rules.actions.values():
            if (
                a.stat not in dice.STATS
                or (a.cost | a.success | a.failure).keys() - self.rules.resources.keys()
            ):
                raise ValueError("未定义的资源或属性")
        self.manifest.options["rules"] = self.rules.model_dump()
        self.manifest.has_special_ui = True

    def normalize_state(self, state, character):
        st = super().normalize_state(state, character)
        for k, r in self.rules.resources.items():
            n = st.get(k, r.default)
            st[k] = max(0, min(r.max, n if type(n) is int else r.default))
        return st

    def on_world_tick(self, days, activity_desc, character, state):
        for k, r in self.rules.resources.items():
            state[k] = min(r.max, state.get(k, r.default) + r.per_day * max(0, days))
        return character, state, ""

    def resolve(self, action, state, hero, full):
        from app.services.attributes import sheet

        a = self.rules.actions.get(action)
        if not a:
            raise ValueError("未定义的动作")
        items = hero.categorized_inventory.consumables
        by_name = {i.name: i for i in items}
        for name, amount in a.materials.items():
            if not by_name.get(name) or by_name[name].quantity < amount:
                raise ValueError("缺少材料 · " + name)
        for k, n in a.cost.items():
            if state[k] < n:
                raise ValueError("不足 · " + self.rules.resources[k].name)
        for k, n in a.cost.items():
            state[k] -= n
        for name, amount in a.materials.items():
            by_name[name].quantity -= amount
        result = dice.roll(
            a.stat,
            a.dc,
            {"属性": sheet(full)[a.stat]["bonus"]},
            advantage=a.edge > 0,
            disadvantage=a.edge < 0,
        )
        ok = result["grade"] >= 3
        for k, n in (a.success if ok else a.failure).items():
            state[k] = min(self.rules.resources[k].max, state[k] + n)
        if ok:
            for name, q in a.award.items():
                if name in by_name:
                    by_name[name].quantity += q
                else:
                    items.append(ConsumableItem(name=name, quantity=q))
        items[:] = [i for i in items if i.quantity > 0]
        state["_last"] = a.name + " · " + dice.public(result)[0]
        state["_seq"] = state.get("_seq", 0) + 1
        return hero, state, [state["_last"]]

    def build_prompt_injection(self, character, state, context):
        base = super().build_prompt_injection(character, state, context)
        base.l4_status.append(
            self.manifest.name
            + " · "
            + "，".join(r.name + str(state[k]) for k, r in self.rules.resources.items())
            + " "
            + str(state.get("_last", ""))
        )
        return base
