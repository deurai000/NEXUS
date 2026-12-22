// Run from the project root with node --test tests/touchpad.test.js
const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/tools.js", "utf8");
const settle = () => new Promise((resolve) => setImmediate(resolve));

function touchpad() {
  const nodes = {}, actions = [], events = {};
  const $ = (id) => nodes[id] ??= {
    style: { setProperty() {} }, nextElementSibling: {},
    setPointerCapture() {}, setAttribute(k, v) { this[k] = v; },
  };
  const window = { addEventListener(name, handler) { events[name] = handler; } };
  const context = {
    $, all: () => [], window, document: window, dialog: window,
    page: "remote", disconnected: false, performance, URLSearchParams, AbortSignal,
    localStorage: { getItem: () => "1.5" },
    async fetch(url, options) {
      if (url.endsWith("/permissions")) return { ok: true, json: async () => ({ input: true }) };
      actions.push(Object.fromEntries(options.body));
      return { status: 204 };
    },
  };
  vm.runInNewContext(source, context);
  const pad = $("#pad");
  function touch(type, pointerId, clientX = 0, clientY = 0) {
    pad["onpointer" + type]({ button: 0, pointerId, clientX, clientY });
  }
  return { $, touch, actions, events, context };
}

test("speed, fractional motion, and ordering before a tap", async () => {
  const { touch, actions } = touchpad();
  touch("down", 1);
  for (const x of [6, 7, 8]) touch("move", 1, x);
  touch("up", 1);
  touch("down", 2);
  touch("up", 2);
  await settle();
  assert.deepEqual(actions, [
    { action: "move", x: "9", y: "0" },
    { action: "move", x: "3", y: "0" },
    { action: "click" },
  ]);
});

test("two-finger tap and scrolling without cursor drift", async () => {
  const { touch, actions } = touchpad();
  touch("down", 1);
  touch("down", 2);
  touch("up", 2);
  touch("up", 1);
  touch("down", 1);
  touch("down", 2);
  touch("move", 2, 0, 10);
  touch("up", 2);
  touch("move", 1, 20, 20);
  touch("up", 1);
  await settle();
  assert.deepEqual(actions, [{ action: "secondary" }, { action: "scroll", y: "30" }]);
});

test("drag commits once on release and cancels on interruption", async () => {
  const { $, touch, actions, events } = touchpad();
  for (const event of ["nexus-disconnected", "visibilitychange", "pagehide", "cancel"]) {
    $("#drag").onclick();
    touch("down", 1);
    touch("move", 1, 20, -10);
    if (event === "cancel") touch("cancel", 1);
    else events[event]();
    touch("up", 1);
    assert.equal($("#drag")["aria-pressed"], "false");
  }
  $("#drag").onclick();
  touch("down", 1);
  touch("move", 1, 20, -10);
  assert.deepEqual(actions, []);
  touch("up", 1);
  await settle();
  assert.deepEqual(actions, [{ action: "drag", x: "30", y: "-15" }]);
});

test("disconnect discards queued clicks and movement", async () => {
  const { touch, actions, events } = touchpad();
  touch("down", 1);
  touch("move", 1, 8);
  touch("move", 1, 16);
  touch("up", 1);
  touch("down", 2);
  touch("up", 2);
  events["nexus-disconnected"]();
  await settle();
  assert.deepEqual(actions, [{ action: "move", x: "12", y: "0" }]);
});
