const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/monitor.js", "utf8");

function view() {
  const nodes = {};
  const $ = key => nodes[key] ??= {};
  const context = { $ };
  vm.runInNewContext(source, context);
  const series = { cpu: [], gpu: [], ram: [], storage: [], net: [], battery: [] };
  return { $, series, render: data => context.renderMonitor(data, series) };
}

test("reports traffic in both directions and distinguishes zero from missing", () => {
  const { $, series, render } = view();
  render({download_bytes_per_second: 1200000, upload_bytes_per_second: 300000, gpu: 0});
  assert.equal($("#net small").textContent, "↓ 1.2 MB/s · ↑ 300 kB/s");
  assert.equal($("#val-net").textContent, "1.5 MB/s");
  assert.equal($("#val-gpu").textContent, "0%");
  render({});
  assert.equal($("#val-gpu").textContent, "—");
  assert.equal(series.net.length, 0);
  assert.equal($("#battery small").textContent, "No battery reading");
});

test("expanded summary uses only the last 60 valid samples", () => {
  const { $, series, render } = view();
  for (let cpu = 0; cpu <= 60; cpu++) render({cpu});
  assert.equal(series.cpu.length, 60);
  assert.equal($("#cpu .range").textContent, "Min 1% · Avg 30.5% · Max 60%");
  render({cpu: null});
  assert.equal(series.cpu.length, 0);
  assert.equal($("#cpu .range").textContent, "Reading unavailable");
});

test("capacity, temperatures and battery estimates use reported values", () => {
  const { $, render } = view();
  render({ram_used: 5.1, ram_total: 5.74, battery: 40, charging: false,
    battery_seconds: 4200, temperatures: {cpu: 64.2}});
  assert.equal($("#ram small").textContent, "5.1 / 5.7 GiB");
  assert.equal($("#cpu small").textContent, "64.2 °C");
  assert.match($("#gpu small").textContent, /Temp unavailable/);
  assert.equal($("#battery small").textContent, "On battery · ~1 h 10 min left");
});
