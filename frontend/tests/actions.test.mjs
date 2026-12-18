import test from "node:test";
import assert from "node:assert/strict";
import { directive, actions } from "../src/components/center-stage/actions.ts";
test("ordinary actions are unchanged, explicit pacing applies to one turn",()=>{
  assert.equal(directive("正常","",false,"走"),"");
  assert.ok(actions.includes("静心修炼"));
  assert.match(directive("推进","保留悬念",false,"走"),/当前目标.*\n保留悬念/);
  assert.match(directive("慢镜头","",true,"渡口"),/渡口.*约定/);
});
