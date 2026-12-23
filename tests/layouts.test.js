const {test} = require("node:test");
const assert = require("node:assert/strict");
const L = require("../static/js/layouts.js");

test("each preset is valid and creates independent widgets", () => {
  for (const name of ["Study", "Developer", "Gaming", "Work", "Blank"]) {
    const page = L.create(name);
    const data = {version: 1, active: 0, pages: [page]};
    assert.deepEqual(L.parse(JSON.stringify(data)), data);
    page.tiles.length = 0;
    if (name !== "Blank") assert.ok(L.create(name).tiles.length);
  }
});

test("multiple pages, order, theme, width and emoji survive export", () => {
  const data = L.initial();
  data.pages.push(L.create("Developer"));
  data.active = 1;
  const page = data.pages[1];
  page.theme = "Rose";
  const first = page.tiles[0];
  L.move(page.tiles, 0, 2);
  assert.equal(page.tiles[2], first);
  L.move(page.tiles, 2, -1);
  assert.equal(page.tiles[2], first);
  first.width = 3;
  first.icon = "💻";
  assert.deepEqual(L.parse(JSON.stringify(data)), data);
});

test("reject invalid or untrusted dashboard imports", () => {
  for (const invalid of ["{", "null", "[]", " ".repeat(L.maxBytes) + "{}"]) {
    assert.throws(() => L.parse(invalid));
  }
  for (const mutate of [
    d => d.version++, d => d.active = -1, d => d.active = 1,
    d => d.pages.push(L.create("Study")),
    d => d.pages = [], d => d.pages = Array(9).fill(d.pages[0]),
    d => d.pages[0].theme = "unknown", d => d.pages[0].name = " ",
    d => d.pages[0].name = "X".repeat(33), d => d.pages[0].tiles.push(L.widget("clock")),
    d => d.pages[0].tiles[0].type = "__proto__", d => d.pages[0].tiles[0].type = "constructor",
    d => d.pages[0].tiles[0].icon = "<svg>", d => d.pages[0].tiles[0].width = 20,
    d => d.pages[0].tiles[0].url = "https://example.invalid/",
    d => d.pages[0].tiles[0].action = "shutdown",
  ]) {
    const data = L.initial();
    mutate(data);
    assert.throws(() => L.parse(JSON.stringify(data)));
  }
});
