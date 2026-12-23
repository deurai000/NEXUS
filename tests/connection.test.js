const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/dashboard.js", "utf8");

test("a response from before a disconnect cannot restore the controller", async () => {
  const listeners = {}, events = [], offline = { hidden: true };
  let resolve, scheduled;
  const context = {
    page: "home", Event, disconnected: false,
    window: {
      addEventListener: (name, fn) => { listeners[name] = fn; },
      dispatchEvent: event => events.push(event.type),
    },
    document: { hidden: false, addEventListener() {} },
    navigator: { onLine: true },
    clearTimeout() {},
    setTimeout: (_, ms) => { scheduled = ms; },
    api: () => new Promise(done => { resolve = done; }),
    series: {}, redraw() {}, all: () => [],
    $: selector => selector === "#offline" ? offline : null,
  };
  vm.runInNewContext(source.slice(source.indexOf("let connectionGeneration")), context);
  listeners.offline();
  listeners.online();
  resolve();
  await new Promise(done => setImmediate(done));
  assert.equal(offline.hidden, false);
  assert.equal(scheduled, 0);
  const check = offline.onclick();
  resolve();
  await check;
  assert.equal(offline.hidden, true);
  assert.deepEqual(events, ["nexus-disconnected", "nexus-reconnected"]);
});
