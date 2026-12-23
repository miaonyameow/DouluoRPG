import test from "node:test";
import assert from "node:assert/strict";
import { modelsReady } from "../src/components/modals/creator/localDraft.ts";
import { formatModelTest, gemini4Thinking, modelListAccess, modelOptions } from "../src/components/modals/modelOptions.ts";

test("Vertex keeps Argon and AI Studio preserves old IDs without suggesting them", () => {
  const id = "gemini-4-argon";
  assert.ok(modelOptions("vertex", id).common.includes(id));
  const studio = modelOptions("gemini", id);
  assert.equal(studio.common.includes(id), false);
  assert.equal(studio.custom, true);
  assert.deepEqual(modelOptions("gemini", id, [id, id]).remote, [id]);
  assert.ok(studio.common.includes("gemini-3.6-flash"));
  assert.ok(modelOptions("vertex", "").common.includes("gemini-3.5-flash"));
});

test("test notices distinguish the request from the reported version without guessing", () => {
  const request = { protocol: "gemini", model: "gemini-4-argon" };
  const result = formatModelTest({ ...request, modelVersion: "gemini-4-carbon" });
  assert.match(result, /请求 gemini-4-argon .*返回 modelVersion gemini-4-carbon（与请求名称不同）/);
  assert.match(formatModelTest(request), /未收到 modelVersion/);
  const same = formatModelTest({ protocol: "vertex", model: "models/gemini-4-argon", modelVersion: "gemini-4-argon" });
  assert.match(same, /返回 modelVersion gemini-4-argon$/);
  assert.doesNotMatch(formatModelTest({ protocol: "openai", model: "local" }), /modelVersion/);
});

test("Gemini 4 suggestions and thinking controls follow the native Google model", () => {
  for (const protocol of ["gemini", "vertex"]) {
    for (const name of ["neon", "hydrogen", "argon", "carbon"]) {
      const id = "gemini-4-" + name;
      const profile = { role: "default", connection: { protocol }, model_name: "models/" + id };
      assert.equal(modelOptions(protocol, "").common.includes(id), protocol === "vertex" || name !== "argon");
      assert.equal(modelOptions(protocol, id, [id]).common.includes(id), false);
      assert.deepEqual(gemini4Thinking(profile, []), {
        isGemini4: true, supportsXHigh: ["neon", "hydrogen"].includes(name),
      });
    }
  }
  const fallback = { role: "default", connection: { protocol: "vertex" }, model_name: "gemini-4-neon" };
  const clerk = { role: "state_clerk", enabled: true, connection: { protocol: "gemini" }, model_name: "gemini-2.5-pro" };
  assert.ok(gemini4Thinking({ role: "narrator", enabled: false }, [fallback]).supportsXHigh);
  assert.equal(gemini4Thinking({ role: "danmaku", enabled: false }, [fallback, clerk]).isGemini4, false);
  assert.equal(gemini4Thinking({ ...fallback, connection: { protocol: "openai" } }, []).isGemini4, false);
});

test("Vertex catalog supports ADC and saved keys but excludes relays and cleared keys", () => {
  const item = { base_url: "", api_key: "", connection: { protocol: "vertex", project: "test", auth: "adc" } };
  assert.equal(modelListAccess(item).canFetch, true);
  item.connection.auth = "service_account";
  assert.equal(modelListAccess(item).canFetch, false);
  item.has_api_key = true;
  assert.equal(modelListAccess(item).canFetch, true);
  assert.equal(modelListAccess({ ...item, clear_api_key: true }).canFetch, false);
  for (const auth of ["relay_key", "relay_bearer"]) {
    item.connection.auth = auth;
    assert.equal(modelListAccess(item).canFetch, false);
  }
});

test("model suggestions work offline and legacy profiles use OpenAI-compatible IDs", () => {
  const legacy = modelOptions(undefined, "gpt-4o");
  assert.deepEqual(legacy, modelOptions("openai", "gpt-4o"));
  assert.equal(legacy.custom, false);
  assert.ok(legacy.common.some(id => id.startsWith("deepseek-")));
  for (const [protocol, prefix] of [["gemini", "gemini-"], ["vertex", "gemini-"], ["anthropic", "claude-"]]) {
    const { common, remote, custom } = modelOptions(protocol, "");
    assert.ok(common.length > 0 && common.every(id => id.startsWith(prefix)));
    assert.deepEqual(remote, []);
    assert.equal(custom, true);
    assert.equal(modelOptions(protocol, common[0]).custom, false);
  }
});

test("remote models take priority over duplicate suggestions without hiding other choices", () => {
  const models = [" gpt-4o ", "local/Story", "local/Story", " ", ""];
  const { remote, common, custom } = modelOptions("openai", "local/Story", models);
  assert.deepEqual(remote, ["gpt-4o", "local/Story"]);
  assert.ok(!common.includes("gpt-4o") && common.includes("gpt-4o-mini"));
  assert.equal(custom, false);
  assert.equal(modelOptions("openai", "gpt-4o", models).custom, false);
});

test("a missing or differently cased model stays editable after a list refresh", () => {
  for (const models of [undefined, [], ["local/story", "gpt-4o"]]) {
    assert.equal(modelOptions("openai", "local/Story", models).custom, true);
    assert.equal(modelOptions("openai", "gpt-4o", models).custom, false);
  }
});

test("ADC can start without an API key, missing keys cannot", () => {
  const p = {
    role: "default",
    model_name: "gemini",
    enabled: true,
    api_key: "",
    connection: { protocol: "vertex", auth: "adc", project: "test" },
  };
  assert.equal(modelsReady([p]), true);
  assert.equal(modelsReady([{ ...p, connection: { protocol: "vertex", auth: "express" } }]), false);
  assert.equal(modelsReady([{ ...p, model_name: "" }]), false);
});
