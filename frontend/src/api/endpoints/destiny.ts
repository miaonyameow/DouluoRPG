import { requestJson } from "../http.ts";
import type { SaveItem } from "../client.ts";

export interface WorldLine {
  id:number; name:string; current_turn:number; current_location:string; current_date:string;
  hero:string; revision:number; known:number; gold_coins:number; cover:string|null;
  events:string[]; fates:Record<string,string>; moments:string[]; affiliations:string[]; honored:number;
  note:string|null; anchor_id:number|null; turns:number[];
}
export interface Anchor {
  id:number; source_id:number|null; source_name:string; title:string; note:string; turn:number; bytes:number;
}
export type Destiny = {paths:WorldLine[]; anchors:Anchor[]};
export const destinyApi = {
  destiny:()=>requestJson<Destiny>("/api/destiny"),
  anchor:(path:WorldLine,turn:number,title:string,note:string)=>requestJson<{id:number}>(
    "/api/destiny/saves/"+path.id+"/anchors",{method:"POST",body:JSON.stringify({turn,title,note,revision:path.revision})}),
  fork:(id:number,name:string,cover:string,note:string)=>requestJson<SaveItem>(
    "/api/destiny/anchors/"+id+"/fork",{method:"POST",body:JSON.stringify({name,cover,note})}),
  removeAnchor:(id:number)=>requestJson<void>("/api/destiny/anchors/"+id,{method:"DELETE"}),
};
