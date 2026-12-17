(() => {
  const order = $("#widgetOrder"),
    rows = all(".widgetRow"),
    targets = all("#shortcutTarget option").map((o) => o.value),
    icons = all("#shortcutIcon option").map((o) => o.value);
  const defaults = [
    { title: "Live Screen", target: "page:screen", icon: "monitor-play" },
    { title: "Remote", target: "page:remote", icon: "touchpad" },
    { title: "Files", target: "page:files", icon: "folder-sync" },
  ];
  const normal = rows.map((row) => ({
    id: row.dataset.id,
    size: row.dataset.id === "shortcuts" ? "3" : "1",
    visible: true,
  }));
  let links = defaults.slice(),
    layouts = [];
  function valid(data) {
    if (
      data?.version !== 1 ||
      !Array.isArray(data.cards) ||
      data.cards.length !== rows.length ||
      new Set(data.cards.map((c) => c.id)).size !== rows.length ||
      !data.cards.every(
        (c) =>
          normal.some((n) => n.id === c.id) &&
          ["1", "2", "3"].includes(c.size) &&
          typeof c.visible === "boolean",
      ) ||
      !Array.isArray(data.links) ||
      data.links.length > 6 ||
      !data.links.every(
        (l) =>
          typeof l.title === "string" &&
          l.title.length <= 18 &&
          targets.includes(l.target) &&
          icons.includes(l.icon),
      )
    )
      throw Error("Choose a valid NEXUS v3 layout.");
    return data;
  }
  function current() {
    return {
      version: 1,
      cards: Array.from(order.children, (row) => ({
        id: row.dataset.id,
        size: row.querySelector("select").value,
        visible: row.querySelector("input").checked,
      })),
      links: links.slice(),
    };
  }
  function button(label, action) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.onclick = action;
    return b;
  }
  function write() {
    const data = current(),
      preview = $("#layoutPreview");
    preview.replaceChildren();
    data.cards.forEach((c, index) => {
      const el = $("#" + c.id);
      el.style.order = index;
      el.dataset.width = c.size;
      if (c.visible) {
        const tile = document.createElement("div");
        tile.style.gridColumn = "span " + c.size;
        tile.textContent =
          order.children[index].querySelector("label").textContent;
        preview.append(tile);
      }
    });
    $("#customLinks").replaceChildren();
    $("#editLinks").replaceChildren();
    links.forEach((l, i) => {
      const b = button(l.title, () => {
        const [kind, id] = l.target.split(":");
        if (kind === "page") openPanel(id);
        else command("launch", { app_id: id });
      });
      b.prepend(symbol(l.icon));
      $("#customLinks").append(b);
      const row = document.createElement("div");
      row.className = "line";
      row.append(
        l.title,
        button("Remove", () => {
          links.splice(i, 1);
          write();
        }),
      );
      $("#editLinks").append(row);
    });
    if (!links.length)
      $("#customLinks").append(
        button("Add shortcut", () => openPanel("custom")),
      );
    save();
    try {
      localStorage.setItem("nexus.studio", JSON.stringify(data));
    } catch {
      notify("Layout could not be saved.");
    }
  }
  function apply(data) {
    valid(data);
    for (const c of data.cards) {
      const row = rows.find((r) => r.dataset.id === c.id);
      row.querySelector("select").value = c.size;
      row.querySelector("input").checked = c.visible;
      order.append(row);
    }
    links = data.links.slice();
    write();
  }
  function library() {
    $("#savedLayouts").replaceChildren();
    layouts.forEach((entry, i) => {
      const row = document.createElement("div");
      row.className = "row";
      row.append(
        button(entry.name, () => apply(entry.data)),
        button("Delete", () => {
          if (confirm("Delete this saved layout?")) {
            layouts.splice(i, 1);
            library();
          }
        }),
      );
      $("#savedLayouts").append(row);
    });
    try {
      localStorage.setItem("nexus.layouts", JSON.stringify(layouts));
    } catch {
      notify("Cannot store layouts.");
    }
  }
  try {
    const saved = JSON.parse(localStorage.getItem("nexus.studio"));
    if (saved) apply(saved);
    else {
      order.lastElementChild.querySelector("select").value = "3";
      write();
    }
    layouts = JSON.parse(localStorage.getItem("nexus.layouts") || "[]").filter(
      (l) => typeof l.name === "string" && valid(l.data),
    );
    library();
  } catch {
    notify("Stored layout unavailable. Use Reset to restore defaults.");
  }
  order.onchange = write;
  for (const row of rows) {
    for (const b of row.querySelectorAll("[data-step]"))
      b.onclick = () => {
        const next =
          b.dataset.step === "1"
            ? row.nextElementSibling
            : row.previousElementSibling;
        if (next) {
          if (b.dataset.step === "1") next.after(row);
          else next.before(row);
          write();
          b.focus();
        }
      };
    const grip = row.querySelector(".grip");
    grip.onpointerdown = (e) => {
      grip.setPointerCapture(e.pointerId);
      row.classList.add("moving");
    };
    grip.onpointermove = (e) => {
      if (!row.classList.contains("moving")) return;
      const other = rows.find((r) => {
        const box = r.getBoundingClientRect();
        return r !== row && e.clientY > box.top && e.clientY < box.bottom;
      });
      if (!other) return;
      if (other.getBoundingClientRect().top > row.getBoundingClientRect().top)
        other.after(row);
      else other.before(row);
      grip.setPointerCapture(e.pointerId);
    };
    grip.onpointercancel = grip.onpointerup = () => {
      row.classList.remove("moving");
      write();
    };
  }
  $("#saveLayout").onsubmit = (e) => {
    e.preventDefault();
    const name = $("#layoutName").value.trim();
    if (!name) return;
    const idx = layouts.findIndex((l) => l.name === name);
    if (idx !== -1 && !confirm("Replace the saved layout?")) return;
    layouts[idx === -1 ? layouts.length : idx] = { name, data: current() };
    library();
    e.target.reset();
  };
  $("#newShortcut").onsubmit = (e) => {
    e.preventDefault();
    if (links.length >= 6) return notify("Remove a shortcut first.");
    const title = $("#shortcutName").value.trim();
    if (!title) return;
    links.push({
      title,
      target: $("#shortcutTarget").value,
      icon: $("#shortcutIcon").value,
    });
    $("#custom input[value=shortcuts]").checked = true;
    write();
    e.target.reset();
  };
  $("#resetLayout").onclick = () => {
    if (confirm("Reset the current layout? Saved layouts will stay."))
      apply({ version: 1, cards: normal, links: defaults });
  };
  $("#exportLayout").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(current(), null, 2)], {
        type: "application/json",
      }),
    );
    a.download = "NEXUS-layout.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  };
  $("#importLayout").onclick = () => $("#layoutFile").click();
  $("#layoutFile").onchange = async (e) => {
    try {
      const file = e.target.files[0];
      if (!file || file.size > 32768) throw Error();
      const data = valid(JSON.parse(await file.text()));
      if (confirm("Apply this layout to Home?")) apply(data);
    } catch {
      notify("Invalid layout. Choose a NEXUS v3 JSON file.");
    }
    e.target.value = "";
  };
})();
