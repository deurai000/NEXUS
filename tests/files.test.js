const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/files.js", "utf8");

function view() {
  const nodes = {}, events = {};
  const $ = id => nodes[id] ??= {
    querySelector: $, replaceChildren() {}, append() {}, setAttribute() {},
  };
  const document = { createElement: () => $(Symbol()), addEventListener(k,f) { events[k] = f; } };
  const context = { $, window: document, document, URLSearchParams, notify() {} };
  vm.runInNewContext(source, context);
  return { $, context, events };
}

test("retry skips completed uploads and keeps unsent files in order", async () => {
  const { $, context } = view();
  const sent = [];
  context.setupUploads(async file => {
    sent.push(file.name);
    if (sent.length === 2) {
      $("#stopBatch").onclick();
      throw Error("interrupted");
    }
  }, () => {});
  $("input").files = ["a", "b", "c"].map(name => ({name,size:1}));
  $("input").onchange();
  const send = () => $("#upload").onsubmit({preventDefault() {}});
  await send();
  assert.deepEqual(sent, ["a","b"]);
  assert.match($("#transferStatus").textContent, /Batch stopped/);
  await send();
  assert.deepEqual(sent, ["a","b","b","c"]);
  assert.equal($("button.primary").disabled, true);
});

test("empty and oversized uploads are rejected before transmission", async () => {
  const { $, context } = view();
  let calls = 0;
  context.setupUploads(async () => calls++, () => {});
  $("input").files = [0, 50 * 1024 ** 2 + 1].map(size => ({size, name:"test.pdf"}));
  $("input").onchange();
  await $("#upload").onsubmit({preventDefault() {}});
  assert.equal(calls, 0);
  assert.match($("#transferStatus").textContent, /50 MiB/);
});

test("a late clipboard read never restores cleared text or overwrites new typing", async () => {
  const { $, context, events } = view();
  let finish;
  context.setupClipboard(() => new Promise(resolve => { finish = resolve; }));
  for (const clear of [$("#clearClip").onclick, events.pagehide, events["nexus-disconnected"]]) {
    const pending = $("#readClip").onclick();
    clear();
    finish({text:"old"});
    await pending;
    assert.equal($("#clip").value, "");
  }
  const pending = $("#readClip").onclick();
  $("#clip").value = "new";
  $("#clip").oninput();
  finish({text:"old"});
  await pending;
  assert.equal($("#clip").value, "new");
});

test("clipboard writes are explicit and blocked when a request is pending", async () => {
  const { $, context } = view();
  const commands = [];
  context.setupClipboard(async (_, body) => commands.push(body.get("text")));
  $("#clip").value = "hello";
  $("#clip").oninput();
  assert.equal(commands.length, 0);
  await Promise.all([$("#pushClip").onclick(), $("#pushClip").onclick()]);
  assert.deepEqual(commands, ["hello"]);
});
