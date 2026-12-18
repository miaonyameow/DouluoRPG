import { requestJson } from "../http.ts";

export type SearchPage = {
  items: {id:number; turn:number; favorite:boolean; excerpt:string}[];
  chapters: {chapter:number; first:number; last:number}[];
  more:boolean;
};
export type Passage = {id:number; turn:number; content:string; action:string; favorite_text:string};
const base = (sid:number) => "/api/saves/"+sid+"/reading";
export const readingApi = {
  searchTurns(sid:number,q:string,favorites:boolean,chapter:number,offset:number) {
    const params=new URLSearchParams({q, favorites:String(favorites),chapter:String(chapter),offset:String(offset)});
    return requestJson<SearchPage>(base(sid)+"?"+params);
  },
  readPassage:(sid:number,turn:number)=>requestJson<Passage>(base(sid)+"/"+turn),
  favorite:(sid:number,id:number,text:string)=>requestJson<{favorite_text:string}>(base(sid)+"/"+id+"/favorite",{
    method:"PUT",body:JSON.stringify({text}),
  }),
};
