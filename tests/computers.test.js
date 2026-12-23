const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/computers.js", "utf8");
const ctx = { URL, location: { origin: "https://my.duckdns.org:8443" } };
vm.runInNewContext(source, ctx);

test("saved computers use separate HTTPS origins", () => {
  for (const host of ["work.duckdns.org", "nexus.local", "work.tail123.ts.net"]) {
    const address = "https://" + host + ":8443";
    assert.equal(ctx.pcOrigin(address + "/"), address);
  }
});
test("reject pairing credentials, self, unsafe hosts and unexpected ports", () => {
  for (const value of [ctx.location.origin, "http://pc.local:8443", "https://pc.local:5000",
    "https://pc.local:8443/pair#token=secret", "https://pc.local:8443/?token=x",
    "https://a:b@pc.local:8443", "https://pc.local.example.com:8443", "https://127.0.0.1:8443"])
    assert.throws(() => ctx.pcOrigin(value));
});
