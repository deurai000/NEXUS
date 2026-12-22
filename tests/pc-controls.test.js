const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/pc-controls.js", "utf8");

async function setup(page, permissions) {
  const calls = [], events = {}, nodes = {};
  const $ = id => nodes[id] ??= {focus() {}};
  $("#host").textContent = "Test PC";
  const target = { addEventListener(name, fn) { events[name] = fn; } };
  const button = { dataset: page === "power" ? {power:"restart"} : {mode:"external"},
    textContent: "Action" };
  const dialog = { showModal() { this.open = true; }, close() { this.open = false; } };
  const context = { page, $, all: () => [button], dialog, window:target, document:target,
    disconnected: false, screens() {}, setTimeout() {},
    async api(path, fields) {
      if (!fields) return permissions;
      calls.push(JSON.stringify([path, fields]));
    },
  };
  vm.runInNewContext(source, context);
  context.setupPCControls();
  await new Promise(resolve => setImmediate(resolve));
  return { $, calls, events, button, dialog };
}

test("separate permissions and explicit cancellation", async () => {
  const p = await setup("power", {projection:true});
  assert.equal(p.button.disabled,true);
  p.button.onclick();
  assert.ok(!p.dialog.open);
  const q = await setup("screens", {projection:true});
  q.button.onclick();
  assert.ok(q.dialog.open);
  q.$("#cancelControl").onclick();
  assert.equal(q.dialog.open,false);
  assert.equal(q.calls.length,0);
});

test("projection requires a matching confirmation and sends once", async () => {
  const p = await setup("screens", {projection:true});
  p.button.onclick();
  const approve = p.$("#approve").onclick;
  await Promise.all([approve(), approve()]);
  assert.deepEqual(p.calls,[JSON.stringify(["displays/control",{mode:"external",confirm:"external"}])]);
});

test("disconnect dismisses stale power confirmations", async () => {
  const p = await setup("power", {power:true});
  p.button.onclick();
  const old = p.$("#approve").onclick;
  p.events["nexus-disconnected"]();
  await old();
  assert.equal(p.calls.length,0);
  assert.equal(p.button.disabled,true);
  await p.events["nexus-reconnected"]();
  p.button.onclick();
  await p.$("#approve").onclick();
  assert.deepEqual(p.calls,[JSON.stringify(["power",{action:"restart",confirm:"restart"}])]);
});
