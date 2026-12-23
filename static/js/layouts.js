// Only registered widget IDs can appear in a layout. No URLs or commands are imported.
const Layouts = (() => {
  const widgets = {
    clock: ["Clock", "clock"],
    focus: ["Focus timer", "history"],
    media: ["Media", "music-2", "/media"],
    cpu: ["CPU", "cpu", "/monitor"],
    gpu: ["GPU", "monitor-activity", "/monitor"],
    ram: ["Memory", "memory-stick", "/monitor"],
    battery: ["Battery", "activity", "/monitor"],
    storage: ["Storage", "hard-drive", "/monitor"],
    apps: ["Applications", "grid-2x2", "/applications"],
    spaces: ["Workspaces", "layers", "/workspaces"],
    files: ["Files", "folder-sync", "/files"],
    remote: ["Remote", "touchpad", "/remote"],
    desktop: ["Live Desktop", "monitor-play", "/screen"],
    displays: ["Displays", "monitor", "/displays"],
    presentation: ["Presentation", "presentation", "/presentation"],
    windows: ["Windows", "panels-top-left", "/windows"],
  };
  const themes = ["Iris", "Lagoon", "Amber", "Rose"];
  const presets = {
    Study: ["Iris", "clock", "focus", "files", "media", "presentation"],
    Developer: ["Lagoon", "cpu", "ram", "storage", "spaces", "windows", "desktop"],
    Gaming: ["Rose", "media", "gpu", "cpu", "apps", "remote", "displays"],
    Work: ["Amber", "clock", "spaces", "presentation", "files", "remote", "battery"],
    Blank: ["Iris"],
  };
  const storageKey = "nexus.dashboards.v1";
  const maxBytes = 65536, maxPages = 8;
  function widget(type) {
    return {type, width: ["clock", "media"].includes(type) ? 2 : 1, icon: ""};
  }
  function create(name) {
    const [theme, ...types] = presets[name];
    return {name, theme, tiles: types.map(widget)};
  }
  function initial() {
    return {version: 1, active: 0, pages: [create("Study")]};
  }
  function validText(value, length) {
    return typeof value === "string" && value.length <= length &&
      !/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069<>]/u.test(value);
  }
  function check(ok) {
    if (!ok) throw Error("Invalid dashboard file. Check the version, names and widgets.");
  }
  function shape(value, keys) {
    check(value && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value, k)));
  }
  function validate(data) {
    shape(data, ["version", "active", "pages"]);
    check(data.version === 1 && Array.isArray(data.pages) && data.pages.length >= 1 &&
      data.pages.length <= maxPages && Number.isInteger(data.active) &&
      data.active >= 0 && data.active < data.pages.length);
    const names = new Set();
    for (const page of data.pages) {
      shape(page, ["name", "theme", "tiles"]);
      check(validText(page.name, 32) && page.name.trim() && themes.includes(page.theme));
      check(!names.has(page.name.trim()));
      names.add(page.name.trim());
      check(Array.isArray(page.tiles) && page.tiles.length <= Object.keys(widgets).length);
      const seen = new Set();
      for (const tile of page.tiles) {
        shape(tile, ["type", "width", "icon"]);
        check(typeof tile.type === "string" && Object.hasOwn(widgets, tile.type) &&
          !seen.has(tile.type) && [1, 2, 3].includes(tile.width) && validText(tile.icon, 12));
        seen.add(tile.type);
      }
    }
    return data;
  }
  function parse(text) {
    if (new TextEncoder().encode(text).length > maxBytes) throw Error("Choose a file under 64 KiB.");
    let data;
    try { data = JSON.parse(text); }
    catch { throw Error("Choose a valid dashboard JSON file."); }
    return validate(data);
  }
  function move(tiles, from, to) {
    if (from === to || !tiles[from] || !tiles[to]) return;
    tiles.splice(to, 0, tiles.splice(from, 1)[0]);
  }
  return {widgets, themes, presets, storageKey, maxBytes, maxPages, widget, create, initial,
    validate, parse, move};
})();
if (typeof module !== "undefined") module.exports = Layouts;
