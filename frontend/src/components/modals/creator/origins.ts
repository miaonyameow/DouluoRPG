import type { EraType, MartialSoulCatalogItem } from "../../../api/client.ts";
import type { Adventure } from "./payload.ts";
import { ERA_META } from "./rules.ts";
import { computeTieredMaxMp } from "../../../rules/soulPower.ts";
import { NEW_AVATAR } from "../../pixel/wardrobe/model.ts";

export const paths = {quick:"快速冒险", standard:"标准建卡", fate:"命运开局", free:"自由建卡"};
export type Path = keyof typeof paths;
export const options = {
  home: ["渡口船家", "药铺学徒", "山村铁匠", "流浪戏班"],
  nature: ["谨慎好奇", "仗义直爽", "安静敏锐", "顽皮机灵"],
  goal: ["找到失踪的亲人", "考进魂师学院", "为故乡寻找解药", "走遍大陆"],
  omen: ["一枚发烫的铜币", "一封没有署名的信", "一片不融的雪", "一只金瞳小兽"],
};
export const defaultOrigin = {
  era:"douluo_1" as EraType, name:"", soul:"", home:0, nature:0, goal:0, omen:0, gender:"未设定",
  seed:0, choice:"", generate:true,
};
export type Origin = typeof defaultOrigin;
export function randomName() {
  const pick = (s:string) => s[Math.floor(Math.random()*s.length)];
  return pick("林陆叶顾沈谢宁江温许宋白") + pick("云清星松景知明望晚长南青") + pick("川舟月宁雪澜微秋风野溪山");
}
export function eligible(all: MartialSoulCatalogItem[], era: EraType) {
  return all.filter(m => !m.era_tags.length || m.era_tags.includes(era));
}

export function roll(origin: Origin, catalog: MartialSoulCatalogItem[]) {
  if (!catalog.length) throw new Error("武魂库尚未载入");
  let state = origin.seed + 37*origin.home + 313*origin.nature + 907*origin.omen;
  function next() {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return state / 4294967296;
  }
  const weights = catalog.map(item => ({D:12,C:9,B:6,A:3,S:1,SS:0.2}[item.quality_grade]));
  let value = next()*weights.reduce((sum,x)=>sum+x,0);
  const soul = catalog.find((_,i)=>(value -= weights[i]) < 0) ?? catalog[0];
  const power = 1 + Math.floor((next()+next())*5);
  return {soul,power};
}

export function startCard(mode: Path, origin: Origin, catalog: MartialSoulCatalogItem[]): Adventure {
  const fate = mode === "fate";
  const {soul,power} = fate ? roll(origin,catalog) :
    {soul:catalog.find(s=>s.id===origin.soul) ?? catalog[0],power:8};
  const meta = ERA_META[origin.era];
  const name = origin.name.trim() || "无名旅者";
  const age = fate ? 6 : 12;
  const background = mode==="quick" ? "独自踏上旅途，打算前往最近的学院。" :
    "出身"+options.home[origin.home]+"，从小就想"+options.goal[origin.goal]+"。"+
    (fate ? "觉醒前夜，曾遇见"+options.omen[origin.omen]+"。" : "");
  const scene = fate ? "仪式结束，水晶留下了一道细纹。我刚刚觉醒了"+soul.name+"，先天魂力"+power+"级。"
    : "雨停了。有人匆匆从我身旁跑过，落下一枚刻着学院徽记的旧木牌。";
  const opening = scene + (origin.choice ? "我决定"+origin.choice+"。" : "");
  const mp = computeTieredMaxMp(power);
  return {
    name:name+"的斗罗之旅", era:origin.era, current_location:meta.defaultLoc,
    current_date:meta.defaultDate, season:"夏季", start_year:meta.defaultYear,
    narrative_pov:"second",writing_style:"douluo_canon",enabled_mods:[],
    is_awakening_start:fate, opening_pitch:opening,auto_generate_opening:origin.generate,
    character:{
      name,title:"",long_lore:"",avatar_config:NEW_AVATAR,status_tags:["初入斗罗"],enable_douluo:true,
      gold_coins:20,categorized_inventory:{equipment:[],soul_tools:[],tokens:[],consumables:[]},
      profile:{age,birth_year:meta.defaultYear-age,gender:origin.gender,sexual_orientation:"",
        personality:mode==="quick"?"":options.nature[origin.nature],background,appearance:"",combat_style:"",summary_card:""},
      douluo_state:{
        soul_power:power,innate_soul_power:power,current_mp:mp,max_mp:mp,
        cultivation_progress:0,overflow_progress:0,is_bottleneck:false,rank_title:"魂士",
        martial_souls:[{name:soul.name,type:soul.type,quality_grade:soul.quality_grade,
          quality_label:soul.quality_label,attributes:soul.attributes,traits:soul.traits,
          description:soul.description,ringless:soul.ringless_default,rings:[],innate_skills:[]}],
      }
    }
  };
}
