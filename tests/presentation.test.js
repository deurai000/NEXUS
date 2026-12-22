// Run with node --test tests/presentation.test.js from the repository root.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/presentation.js", "utf8");

async function page(input = true, memory = new Map(), now = 10000) {
  const nodes = {}, events = {}, actions = [];
  const $ = id => nodes[id] ??= { classList: { toggle() {} } };
  const buttons = {};
  for (const slide of ["present", "present_current", "next_slide", "previous_slide", "end_show", "fullscreen"]) {
    buttons[slide] = { dataset: { slide }, textContent: slide, querySelector: () => null };
  }
  const target = { addEventListener(name, fn) { events[name] = fn; } };
  const context = {
    $, all: () => Object.values(buttons), document: target, window: target,
    disconnected: false, URLSearchParams, Date: { now: () => now },
    sessionStorage: { getItem: k => memory.get(k) ?? null, setItem: (k,v) => memory.set(k,v) },
    setTimeout() {}, clearTimeout() {},
  };
  vm.runInNewContext(source, context);
  const mock = { input };
  context.setupPresentation(async (route, body) => {
    if (route === "permissions") return { input: mock.input };
    assert.equal(route, "input");
    actions.push(body.get("action"));
    if (mock.failure) throw Error("PC unavailable");
  });
  await new Promise(resolve => setImmediate(resolve));
  return { $, events, buttons, actions, mock, advance(ms) { now += ms; events.visibilitychange(); } };
}

test("elapsed timer survives throttling, pause, resume and a tab reload", async () => {
  const memory = new Map();
  const p = await page(true, memory);
  await p.buttons.present_current.onclick();
  p.advance(3700500);
  assert.equal(p.$("#elapsed").textContent, "01:01:40");
  const q = await page(true, memory, 3710500);
  assert.equal(q.$("#elapsed").textContent, "01:01:40");
  await q.buttons.end_show.onclick();
  q.advance(30000);
  assert.equal(q.$("#elapsed").textContent, "01:01:40");
  q.$("#timerToggle").onclick();
  q.advance(500);
  assert.equal(q.$("#elapsed").textContent, "01:01:41");
  q.$("#timerToggle").onclick();
  q.$("#timerReset").onclick();
  assert.equal(q.$("#elapsed").textContent, "00:00");
});

test("permission denial blocks slide controls but allows timing", async () => {
  const p = await page(false);
  assert.equal(p.buttons.present.disabled, true);
  await p.buttons.present.onclick();
  assert.deepEqual(p.actions, []);
  p.$("#timerToggle").onclick();
  p.advance(65000);
  assert.equal(p.$("#elapsed").textContent, "01:05");
});

test("failed start and duplicate taps never double-send", async () => {
  const p = await page();
  p.mock.failure = true;
  await p.buttons.present.onclick();
  p.advance(4000);
  assert.equal(p.$("#elapsed").textContent, "00:00");
  assert.equal(p.$("#showStatus").textContent, "PC unavailable");
  p.mock.failure = false;
  await Promise.all([p.buttons.next_slide.onclick(), p.buttons.next_slide.onclick()]);
  await p.buttons.previous_slide.onclick();
  await p.buttons.fullscreen.onclick();
  assert.deepEqual(p.actions, ["present", "next_slide", "previous_slide", "fullscreen"]);
});

test("offline controls stay blocked and reconnect rechecks permissions", async () => {
  const p = await page();
  await p.buttons.present.onclick();
  p.events["nexus-disconnected"]();
  await p.buttons.next_slide.onclick();
  p.advance(8000);
  assert.equal(p.$("#elapsed").textContent, "00:08");
  p.mock.input = false;
  await p.events["nexus-reconnected"]();
  assert.equal(p.buttons.next_slide.disabled, true);
  p.mock.input = true;
  await p.events["nexus-reconnected"]();
  assert.equal(p.buttons.next_slide.disabled, false);
  assert.deepEqual(p.actions, ["present"]);
});
