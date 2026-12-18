import test from "node:test";
import assert from "node:assert/strict";
import {lineage} from "../src/components/modals/lineage.ts";
import {api} from "../src/api/client.ts";

test("lineage preserves sibling order, nested forks and detached anchors",()=>{
 const paths=[{id:1},{id:2,anchor_id:5},{id:3,anchor_id:5},{id:4,anchor_id:6},{id:5,anchor_id:7}];
 const anchors=[{id:5,source_id:1},{id:6,source_id:2},{id:7,source_id:null}];
 const tree=lineage({paths,anchors});
 assert.deepEqual(tree.map(e=>[e.type,e.data.id,e.depth]),[
   ["save",1,0],["anchor",5,1],["save",2,2],["anchor",6,3],["save",4,4],["save",3,2],
   ["anchor",7,0],["save",5,1]
 ]);
});
test("anchor creation binds the revision and fork uses a separate endpoint",async t=>{
 const requests=[];
 t.mock.method(globalThis,"fetch",async (url,init)=>{
   requests.push([url,JSON.parse(init.body)]);return Response.json({id:7});
 });
 await api.anchor({id:2,revision:18},9,"点","注");
 await api.fork(7,"路","月","录");
 assert.deepEqual(requests,[
   ["/api/destiny/saves/2/anchors",{turn:9,title:"点",note:"注",revision:18}],
   ["/api/destiny/anchors/7/fork",{name:"路",cover:"月",note:"录"}],
 ]);
});
