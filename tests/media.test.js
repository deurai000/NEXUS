const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/media.js", "utf8");

function player() {
  const nodes = {}, events = {};
  const $ = key => nodes[key] ??= {
    dataset: {}, nextElementSibling: {},
    querySelector: () => $(key + " use"),
    setAttribute(k, v) { this[k] = v; },
  };
  const context = {
    $, all: () => [], disconnected: false, document: {},
    window: { addEventListener(name, fn) { events[name] = fn; } },
    paint(el, value) { el.value = value; },
    setTimeout() {}, clearTimeout() {},
  };
  vm.runInNewContext(source, context);
  return { $, events, context, read: context.setupMedia() };
}

test("playback and mute reflect the player and clear after it closes", async () => {
  const { $, read, context } = player();
  context.api = async () => ({volume: 42, muted: true,
    playback: {state: "playing", title: "<track>", artist: "Example"}});
  await read();
  assert.equal($("#trackTitle").textContent, "<track>");
  assert.equal($("#trackArtist").textContent, "Example");
  assert.equal($("[data-media=play_pause]").title, "Pause");
  assert.equal($("[data-media=mute]").title, "Unmute");
  assert.equal($("#volume").value, 42);
  context.api = async () => ({volume: 20, muted: false, playback: {state: "idle"}});
  await read();
  assert.equal($("#trackArtist").hidden, true);
  assert.equal($("#trackTitle").textContent, "Windows media");
  assert.equal($("[data-media=play_pause]").title, "Play or pause");
});

test("no mixer keeps playback state visible and stale polls cannot override it", async () => {
  const { $, read, context, events } = player();
  let resolve;
  context.api = () => new Promise(done => { resolve = done; });
  const stale = read();
  context.api = async () => ({ volume: null, playback: {state: "paused"} });
  await read();
  resolve({volume: 90, playback: {state: "playing"}});
  await stale;
  assert.equal($("#volume").disabled, true);
  assert.equal($("[data-media=play_pause]").title, "Play");
  events["nexus-disconnected"]();
  assert.equal($("#playbackState").textContent, "Playback status unavailable");
});

test("last slider change follows a pending volume command", async () => {
  const { $, context } = player();
  const values = [];
  let release;
  context.api = (_, data) => {
    values.push(data.value);
    return new Promise(done => { release = done; });
  };
  for (const value of ["20", "40", "80"]) {
    $("#volume").value = value;
    $("#volume").onchange();
  }
  release({volume:20});
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(values, ["20", "80"]);
  release({volume:80});
});
