(() => {
  const L = Layouts, root = $("#boards"), grid = $("#boardGrid");
  const message = text => { $("#boardMessage").textContent = text; };
  let saved = L.initial(), draft = null, refreshTimer, generation = 0;
  let finish = 0, remaining = 1500;
  try {
    const text = localStorage.getItem(L.storageKey);
    if (text !== null) saved = L.parse(text);
  } catch {
    message("Cannot read saved pages. Showing Study until you save or import a layout.");
  }

  function node(tag, text) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function button(label, action, icon) {
    const el = node("button");
    el.type = "button";
    el.title = label;
    el.setAttribute("aria-label", label);
    el.append(icon ? symbol(icon) : label);
    el.onclick = action;
    return el;
  }
  function choices(select, items) {
    select.replaceChildren(...items.map(([value, label]) => new Option(label, value)));
  }
  function commit(data) {
    try {
      L.validate(data);
      localStorage.setItem(L.storageKey, JSON.stringify(data));
    } catch (error) {
      message(error.name === "Error" ? error.message : "Cannot save. Allow browser storage and try again.");
      return;
    }
    saved = data;
    draft = null;
    message("");
    render();
  }
  function edit(data) {
    draft = data;
    const page = data.pages[data.active];
    $("#boardName").value = page.name;
    $("#boardTheme").value = page.theme;
    message("");
    render();
  }
  choices($("#boardPreset"), Object.keys(L.presets).map(k => [k, k]));
  choices($("#boardTheme"), L.themes.map(k => [k, k]));
  $("#boardEdit").onclick = () => edit(structuredClone(saved));
  $("#boardNew").onclick = () => {
    $("#boardCreate").hidden = false;
    $("#boardPreset").focus();
  };
  $("#boardDismiss").onclick = () => { $("#boardCreate").hidden = true; };
  $("#boardCreate").onsubmit = event => {
    event.preventDefault();
    if (saved.pages.length >= L.maxPages) return;
    const next = structuredClone(saved);
    const page = L.create($("#boardPreset").value);
    let n = 2;
    while (next.pages.some(p => p.name === page.name)) page.name = $("#boardPreset").value + " " + n++;
    next.active = next.pages.push(page) - 1;
    edit(next);
    $("#boardName").select();
  };
  $("#boardName").oninput = e => { draft.pages[draft.active].name = e.target.value; };
  $("#boardTheme").onchange = e => {
    root.dataset.theme = draft.pages[draft.active].theme = e.target.value;
  };
  $("#boardAdd").onclick = () => {
    const type = $("#boardPicker").value;
    if (!type) return;
    draft.pages[draft.active].tiles.push(L.widget(type));
    render();
    grid.lastElementChild.querySelector(".grip").focus();
  };
  $("#boardCancel").onclick = () => { draft = null; message(""); render(); };
  $("#boardSave").onclick = () => {
    const page = draft.pages[draft.active];
    page.name = page.name.trim();
    if (!page.name || draft.pages.some(p => p !== page && p.name === page.name)) {
      message("Give each page a different, non-empty name.");
      $("#boardName").focus();
      return;
    }
    commit(draft);
  };
  $("#boardDelete").onclick = () => {
    if (draft.pages.length < 2 || !confirm("Delete this dashboard page?")) return;
    const next = structuredClone(draft);
    next.pages.splice(next.active, 1);
    next.active = Math.max(0, next.active - 1);
    commit(next);
  };
  $("#boardExport").onclick = () => {
    const link = node("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(saved, null, 2)], {type: "application/json"}));
    link.download = "NEXUS-dashboards.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  };
  $("#boardImport").onclick = () => $("#boardFile").click();
  $("#boardFile").onchange = async event => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    try {
      if (file.size > L.maxBytes) throw Error("Choose a file under 64 KiB.");
      const data = L.parse(await file.text());
      if (!draft && confirm("Replace all your pages with " + data.pages.length + " imported page(s)?"))
        commit(data);
    } catch (error) { message(error.message); }
  };

  function editor(card, tile, index, tiles) {
    const controls = node("div");
    controls.className = "tile-controls";
    const name = L.widgets[tile.type][0];
    function move(to) {
      L.move(tiles, index, to);
      render();
      grid.children[to].querySelector(".grip").focus();
    }
    const grip = button("Drag " + name, null, "grip-vertical");
    grip.className = "grip";
    grip.onpointerdown = e => {
      if (!e.isPrimary || e.button !== 0) return;
      grip.setPointerCapture(e.pointerId);
      card.classList.add("dragging");
    };
    function target(e) {
      return document.elementFromPoint(e.clientX, e.clientY)?.closest(".board-tile");
    }
    function reset() {
      card.classList.remove("dragging");
      grid.querySelector(".drop")?.classList.remove("drop");
    }
    grip.onpointermove = e => {
      if (!grip.hasPointerCapture(e.pointerId)) return;
      grid.querySelector(".drop")?.classList.remove("drop");
      target(e)?.classList.add("drop");
      if (e.clientY < 48) window.scrollBy(0, -20);
      if (e.clientY > innerHeight - 48) window.scrollBy(0, 20);
    };
    grip.onlostpointercapture = reset;
    grip.onpointercancel = reset;
    grip.onpointerup = e => {
      if (!grip.hasPointerCapture(e.pointerId)) return;
      const to = [...grid.children].indexOf(target(e));
      reset();
      if (to >= 0 && to !== index) move(to);
    };
    const up = button("Move " + name + " earlier", () => move(index - 1), "move-up");
    const down = button("Move " + name + " later", () => move(index + 1), "move-down");
    up.disabled = index === 0;
    down.disabled = index === tiles.length - 1;
    const width = node("select");
    choices(width, [[1, "Compact"], [2, "Wide"], [3, "Full row"]]);
    width.setAttribute("aria-label", name + " width");
    width.value = tile.width;
    width.onchange = () => { card.dataset.width = tile.width = Number(width.value); };
    const icon = node("input");
    icon.placeholder = "Icon";
    icon.setAttribute("aria-label", name + " custom icon");
    icon.maxLength = 12;
    icon.value = tile.icon;
    icon.oninput = () => {
      tile.icon = icon.value.trim();
      card.querySelector(".tile-icon").replaceChildren(tile.icon || symbol(L.widgets[tile.type][1]));
    };
    controls.append(grip, up, down, button("Remove " + name, () => {
      tiles.splice(index, 1);
      render();
    }, "x"), width, icon);
    card.append(controls);
  }

  const metrics = ["cpu", "gpu", "ram", "battery", "storage"];
  function tileView(tile, index, tiles) {
    const [name, icon, route] = L.widgets[tile.type];
    const card = node("article");
    card.className = "board-tile";
    card.dataset.width = tile.width;
    card.dataset.widget = tile.type;
    const title = node(route && !draft ? "a" : "div");
    title.className = "tile-title";
    if (route && !draft) title.href = route;
    const badge = node("span");
    badge.className = "tile-icon";
    badge.append(tile.icon || symbol(icon));
    title.append(badge, name);
    if (route && !draft) title.append(symbol("arrow-right"));
    card.append(title);
    if (draft) {
      editor(card, tile, index, tiles);
      return card;
    }
    const value = node("strong", "—");
    if (metrics.includes(tile.type)) {
      const meter = node("meter");
      meter.max = 100;
      meter.hidden = true;
      meter.setAttribute("aria-label", name);
      card.append(value, meter);
    } else if (tile.type === "clock") {
      card.append(value, node("small"));
    } else if (tile.type === "focus") {
      const toggle = button("Start", () => {
        if (finish) finish = 0;
        else {
          remaining ||= 1500;
          finish = Date.now() + remaining * 1000;
        }
        tick();
      });
      card.append(value, toggle, button("Reset focus timer", () => {
        remaining = 1500;
        finish = 0;
        tick();
      }, "rotate-cw"));
    } else if (tile.type === "media") {
      card.append(value);
      for (const [action, label, glyph] of [
        ["previous", "Previous", "skip-back"], ["play_pause", "Play or pause", "play"],
        ["next", "Next", "skip-forward"]]) {
        const control = button(label, async () => {
          control.disabled = true;
          try { await api("media/control", {action}); }
          catch (error) { notify(error.message); }
          finally { control.disabled = false; }
        }, glyph);
        control.disabled = disconnected;
        control.dataset.action = action;
        card.append(control);
      }
    }
    return card;
  }
  const find = type => grid.querySelector('[data-widget="' + type + '"]');
  function tick() {
    if (draft || document.hidden) return;
    const clock = find("clock"), focus = find("focus");
    if (clock) {
      const now = new Date();
      clock.querySelector("strong").textContent = now.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"});
      clock.querySelector("small").textContent = now.toLocaleDateString([], {weekday: "long", month: "long", day: "numeric"});
    }
    if (focus) {
      if (finish) remaining = Math.max(0, Math.ceil((finish - Date.now()) / 1000));
      if (!remaining) finish = 0;
      focus.querySelector("strong").textContent = Math.floor(remaining / 60) + ":" + String(remaining % 60).padStart(2, "0");
      const toggle = focus.querySelector("button");
      toggle.textContent = finish ? "Pause" : remaining === 1500 ? "Start" : remaining ? "Resume" : "Restart";
      toggle.title = toggle.textContent;
      toggle.setAttribute("aria-label", toggle.textContent);
    }
  }
  async function refresh(id) {
    if (draft || document.hidden || disconnected || id !== generation) return;
    const stats = metrics.filter(find), media = find("media");
    if (!stats.length && !media) return;
    const [data, track] = await Promise.all([
      stats.length ? api("system").catch(() => null) : null,
      media ? api("media").catch(() => null) : null,
    ]);
    if (id !== generation) return;
    for (const key of stats) {
      const card = find(key), meter = card.querySelector("meter");
      const value = data?.[key];
      meter.hidden = !Number.isFinite(value);
      if (!meter.hidden) meter.value = value;
      card.querySelector("strong").textContent = meter.hidden ? "—" : Math.round(value) + "%";
    }
    if (media) {
      media.querySelector("strong").textContent = track?.playback?.title || (track ? "Windows media" : "Unavailable");
      const playing = track?.playback?.state === "playing";
      media.querySelector("[data-action=play_pause]").replaceChildren(symbol(playing ? "pause" : "play"));
    }
    refreshTimer = setTimeout(() => refresh(id), 2500);
  }
  function render() {
    generation++;
    clearTimeout(refreshTimer);
    const data = draft || saved, page = data.pages[data.active];
    root.dataset.theme = page.theme;
    $("#boardCreate").hidden = true;
    $("#boardEditor").hidden = !draft;
    $(".board-bar").hidden = $("#boardFiles").hidden = !!draft;
    $("#boardDelete").hidden = data.pages.length === 1 || data.pages.length > saved.pages.length;
    $("#boardNew").disabled = data.pages.length >= L.maxPages;
    $("#boardTabs").replaceChildren(...data.pages.map((p, i) => {
      const tab = button(p.name, () => commit({...saved, active: i}));
      tab.setAttribute("aria-pressed", i === data.active);
      return tab;
    }));
    const available = Object.entries(L.widgets).filter(([key]) => !page.tiles.some(t => t.type === key));
    choices($("#boardPicker"), available.map(([key, [name]]) => [key, name]));
    $("#boardAdd").disabled = $("#boardPicker").disabled = !available.length;
    grid.replaceChildren(...page.tiles.map(tileView));
    if (!page.tiles.length) grid.append(node("p", draft ? "Choose a widget above to get started." : "Choose Edit to add widgets."));
    tick();
    refresh(generation);
  }
  function resume() {
    clearTimeout(refreshTimer);
    refresh(++generation);
  }
  window.addEventListener("nexus-disconnected", () => {
    // The connection event fires before dashboard.js updates its offline flag.
    queueMicrotask(() => {
      if (!draft) render();
    });
  });
  window.addEventListener("nexus-reconnected", () => {
    if (!draft) render();
  });
  document.addEventListener("visibilitychange", resume);
  setInterval(tick, 1000);
  render();
})();
