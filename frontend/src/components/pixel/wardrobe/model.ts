import type { AvatarConfig, PixelAppearance } from "../../../api/client";
import { DEFAULT_AVATAR_CONFIG } from "../../left-panel/avatar.ts";

export type Look = Omit<PixelAppearance,"enabled"> & {
  style: number; outfit: number; extra: number;
  skin: string; hair: string; eye: string; coat: string; trim: string;
};
export type Layer = "face" | "outfit" | "style" | "extra" | "mantle";
export type Dye = "skin" | "hair" | "eye" | "coat" | "boot" | "charm" | "metal" | "cape" | "trim";
type Group = [Layer, string, string, string[], Dye[]];

export const groups: Group[]=[
  ['face','身体','#e3d8bc',['自然','坚定','眨眼','小憩','欢笑','淡然','雀斑','惊讶'],['skin','eye']],
  ['outfit','上装','#efc684',['素体','旅行风衣','学园制服','星术长袍','游侠皮甲','花边洋裙','剑客服','银甲'],['coat','boot']],
  ['style','发型','#aed6c9',['高束马尾','齐耳短发','凌乱短发','长发披肩','双马尾','侧编发','双丸子','无发','齐刘海长发'],['hair','eye']],
  ['extra','配饰','#edbdc7',['无配饰','围巾','蝴蝶结','圆框眼镜','小王冠','宝石项链','花发夹','鹿角'],['charm','metal']],
  ['mantle','披风','#abcfd6',['无披风','旅人斗篷','短肩披','法师披肩','鸦羽','燕尾','绒边斗篷','骑士长披'],['cape','trim']]
];
const hair=['#393046','#6f4b44','#cc9770','#ebb958','#b2aec8','#ad4857','#9470ac','#477b80','#393e60'];
const dyes=['#384159','#49739c','#458275','#b9a169','#c79c79','#b53948','#874062','#efe1d2'];
export const palettes: Record<Dye, [string, string[]]>={
  skin:['肤色',['#feeae3','#ffdbca','#f6c3a4','#e8ab88','#cc8c61','#ae6a52','#8e5244','#6b4239']],
  eye:['瞳色',['#54394a','#8e5948','#e89938','#67bc9f','#5777ad','#cc4061','#975ab2','#a5abcd']],
  coat:['衣色',dyes],boot:['靴色',['#3a3143','#644036','#88513c','#bd8455','#7d95a5','#9a4257','#91567f','#e3d8ce']],
  hair:['发色',hair],charm:['饰色',['#45415c','#5083ce','#48b697','#efb949','#ef9584','#d3383d','#ae59ae','#f4e9db']],
  metal:['金属',['#544958','#b86c43','#d59056','#efb64d','#e1be89','#be8394','#8298aa','#d4d9e1']],
  cape:['披风',['#413450','#3f679a','#387264','#97674e','#c67372','#9f2347','#803988','#ece4e4']],
  trim:['镶边',dyes]
};

// Names are persisted for the original three style fields, numeric layers are append-only.
const hairIds = ["ponytail","bob","spiky","long","twintails","braid","buns","none","straight"];
const outfitIds = ["base","adventurer","uniform","robe","ranger","dress","swordsman","armor"];
const extraIds = ["none","scarf","bow","glasses","crown","necklace","flower","antlers"];

export const inkLook: Look = {
  face:0, outfit:1, style:8, extra:1, mantle:1, bg:0,
  skin:"#ffdbca", eye:"#54394a", hair:"#393e60", coat:"#c79c79", trim:"#b9a169",
  boot:"#88513c", charm:"#d3383d", metal:"#efb64d", cape:"#9f2347",
};
const bounded = (n: number | undefined, count: number, fallback: number) =>
  n != null && Number.isInteger(n) && n >= 0 && n < count ? n : fallback;
const dye = (value: string | undefined, fallback: string) =>
  value && /^#[0-9a-f]{6}$/i.test(value) ? value.toLowerCase() : fallback;

export function toLook(avatar: AvatarConfig): Look {
  const p = avatar.pixel;
  const legacyLong = !p && avatar.body_type === "feminine" && avatar.hair_style === "spiky";
  return {
    face: bounded(p?.face,8,0), mantle: bounded(p?.mantle,8,0), bg: bounded(p?.bg,5,0),
    style: legacyLong ? 3 : bounded(hairIds.indexOf(avatar.hair_style),hairIds.length,2),
    outfit: bounded(outfitIds.indexOf(avatar.outfit_style),outfitIds.length,1),
    extra: bounded(extraIds.indexOf(avatar.accessory),extraIds.length,0),
    skin:dye(avatar.skin_tone,inkLook.skin), eye:dye(avatar.eye_color,inkLook.eye),
    hair:dye(avatar.hair_color,inkLook.hair), coat:dye(avatar.outfit_primary,inkLook.coat),
    trim:dye(avatar.outfit_secondary,inkLook.trim), boot:dye(p?.boot,inkLook.boot),
    charm:dye(p?.charm,inkLook.charm), metal:dye(p?.metal,inkLook.metal), cape:dye(p?.cape,inkLook.cape),
  };
}

export function fromLook(s: Look, base: AvatarConfig): AvatarConfig {
  const {face,mantle,bg,boot,charm,metal,cape} = s;
  return {
    ...base,
    skin_tone:s.skin, hair_color:s.hair, eye_color:s.eye,
    outfit_primary:s.coat, outfit_secondary:s.trim,
    hair_style:hairIds[s.style], outfit_style:outfitIds[s.outfit], accessory:extraIds[s.extra],
    pixel:{enabled:true,face,mantle,bg,boot,charm,metal,cape},
  };
}

export const NEW_AVATAR = fromLook(inkLook, DEFAULT_AVATAR_CONFIG);

export function randomLook(s: Look, locks: Layer[]): Look {
  const next = {...s};
  const pick = <T>(list:T[]) => list[Math.floor(Math.random()*list.length)];
  const used = new Set(groups.filter(([key])=>locks.includes(key)).flatMap(group=>group[4]));
  for (const [key,,,names,fields] of groups) {
    if (locks.includes(key)) continue;
    next[key] = pick(names.map((_,i)=>i).filter(i=>!(key==="style" && i===7 || key==="outfit" && i===0)));
    for (const field of fields) {
      if (!used.has(field)) next[field] = pick(palettes[field][1]);
      used.add(field);
    }
  }
  return next;
}

