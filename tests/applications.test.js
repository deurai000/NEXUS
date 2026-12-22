const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync("static/js/applications.js", "utf8");

test("search matches accents, aliases and reordered words without exposing generated IDs", () => {
  const page = {};
  vm.runInNewContext(source, page);
  assert.ok(page.matchesApp({ id: "vscode", name: "Visual Studio Code" }, "vs code"));
  assert.ok(page.matchesApp({ id: "app-private", name: "Café Music" }, "music cafe"));
  assert.equal(page.matchesApp({ id: "app-private", name: "Player" }, "private"), false);
});

test("workspace draft keeps selection order, drops repeats and is read once", () => {
  const memory = new Map();
  const page = {
    location: { hash: "#new", pathname: "/workspaces" },
    history: { replaceState() {} },
    sessionStorage: { getItem: key => memory.get(key) ?? null, removeItem: key => memory.delete(key) },
  };
  vm.runInNewContext(source, page);
  memory.set("nexus.workspaceDraft", JSON.stringify(["editor", "browser", "editor"]));
  assert.deepEqual([...page.takeWorkspaceDraft()], ["editor", "browser"]);
  assert.deepEqual([...page.takeWorkspaceDraft()], []);
  for (const invalid of ["broken", "[1]", JSON.stringify(Array(7).fill("editor"))]) {
    memory.set("nexus.workspaceDraft", invalid);
    assert.deepEqual([...page.takeWorkspaceDraft()], []);
  }
});
