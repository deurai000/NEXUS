// This file is loaded only by Applications and Workspaces.
async function loadAppCatalog(render) {
  const refresh = $("#scanApps");
  const status = $("#catalogStatus");
  async function load(rescan) {
    refresh.disabled = true;
    status.hidden = false;
    status.textContent = "Finding apps on your PC…";
    try {
      const data = await api("applications", rescan ? {} : undefined);
      refresh.hidden = page === "spaces" && !data.limited;
      render(data.apps, data.limited);
    } catch (error) {
      refresh.hidden = false;
      status.textContent =
        "Couldn't load applications. Check your connection and retry.";
      console.error(error);
    } finally {
      refresh.disabled = false;
    }
  }
  refresh.onclick = () => load(true);
  await load(false);
}

function appIcon(app) {
  const badge = document.createElement("span");
  badge.className = "app-icon";
  badge.setAttribute("aria-hidden", "true");
  if (app.web) {
    badge.append(symbol("globe"));
  } else {
    const img = new Image();
    img.alt = "";
    img.loading = "lazy";
    img.decoding = "async";
    img.onerror = () => {
      badge.classList.add("monogram");
      badge.textContent = Array.from(app.name)[0].toUpperCase();
    };
    img.src = "/api/applications/" + encodeURIComponent(app.id) + "/icon";
    badge.append(img);
  }
  return badge;
}

function matchesApp(app, query) {
  return (app.name + " " + (app.id.startsWith("app-") ? "" : app.id))
    .toLocaleLowerCase()
    .includes(query);
}

function setupApplications(read, store) {
  const defaults = ["chrome", "vscode", "explorer", "notepad"];
  const saved = read("favorites", defaults);
  let favorites = new Set(Array.isArray(saved) ? saved : defaults);
  const search = $("#appSearch");
  const edit = $("#editFavorites");
  const refresh = $("#scanApps");
  loadAppCatalog((apps, limited) => {
    const groups = [$("#pinned"), $("#installed"), $("#web")];
    for (const group of groups) group.replaceChildren();
    const tiles = new Map();
    const available = new Set(apps.map((app) => app.id));
    if (!limited) {
      favorites = new Set(
        [...favorites].filter((id) => available.has(id)).slice(0, 8),
      );
    }
    let editing = false;
    function arrange() {
      const query = search.value.trim().toLocaleLowerCase();
      let matches = 0;
      for (const app of apps) {
        const tile = tiles.get(app.id);
        tile.hidden = !matchesApp(app, query);
        if (!tile.hidden) matches++;
        const pinned = favorites.has(app.id);
        if (editing) tile.setAttribute("aria-pressed", String(pinned));
        else tile.removeAttribute("aria-pressed");
        const dest = groups[!editing && pinned ? 0 : app.web ? 2 : 1];
        if (tile.parentElement !== dest) dest.append(tile);
      }
      for (const group of groups) {
        const count = group.querySelectorAll(
          ".app-launch:not([hidden])",
        ).length;
        group.parentElement.hidden = !count;
        group.previousElementSibling.querySelector("small").textContent = count;
      }
      $("#catalogStatus").textContent = !matches
        ? "No matching applications."
        : editing
          ? favorites.size + " / 8 favorites · Tap to select"
          : limited
            ? "Windows app list unavailable. Showing saved or built-in entries."
            : query
              ? matches + (matches === 1 ? " match" : " matches")
              : apps.filter((app) => !app.web).length +
                " Windows apps detected";
    }
    function toggle(id) {
      const next = new Set(favorites);
      if (!next.delete(id)) {
        if (next.size >= 8)
          return notify("Remove a favorite first. You can keep up to eight.");
        next.add(id);
      }
      if (store("favorites", [...next])) favorites = next;
      arrange();
    }
    edit.hidden = false;
    edit.onclick = () => {
      if (refresh.disabled && !editing) return;
      editing = !editing;
      edit.textContent = editing ? "Done" : "Edit favorites";
      edit.setAttribute("aria-pressed", String(editing));
      refresh.disabled = editing;
      search.value = "";
      arrange();
      window.scrollTo(0, 0);
    };
    for (const app of apps) {
      const tile = $("#appTile").content.firstElementChild.cloneNode(true);
      tile.dataset.app = app.id;
      tile.title = app.name;
      tile.querySelector(".app-label").textContent = app.name;
      tile.prepend(appIcon(app));
      tile.onclick = async () => {
        if (editing) return toggle(app.id);
        tile.disabled = true;
        try {
          await command("launch", { app_id: app.id });
        } finally {
          tile.disabled = false;
        }
      };
      tiles.set(app.id, tile);
    }
    search.oninput = arrange;
    arrange();
  });
}

function workspacePicker(apps, limited) {
  const choices = $("#appChoices");
  const search = $("#appSearch");
  const entries = new Map();
  const names = new Map(apps.map((app) => [app.id, app.name]));
  const nameOf = (id) =>
    names.get(id) || (id.startsWith("app-") ? "Unavailable app" : id);
  function addChoice(app, missing) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.value = app.id;
    label.append(input);
    if (!missing) label.append(appIcon(app));
    label.append(app.name);
    choices.append(label);
    entries.set(app.id, { app, label, input, missing });
  }
  function update() {
    let count = 0,
      matches = 0;
    const query = search.value.trim().toLocaleLowerCase();
    for (const { app, label, input } of entries.values()) {
      if (input.checked) count++;
      label.hidden = !matchesApp(app, query);
      if (!label.hidden) matches++;
    }
    $("#selectedApps").textContent = count + " / 6 selected";
    $("#catalogStatus").textContent = !matches
      ? "No matching applications."
      : limited
        ? "Windows app list unavailable. Try again."
        : "";
    $("#catalogStatus").hidden = matches > 0 && !limited;
  }
  choices.replaceChildren();
  for (const app of apps) addChoice(app, false);
  search.oninput = update;
  choices.onchange = (event) => {
    if (choices.querySelectorAll(":checked").length > 6) {
      event.target.checked = false;
      notify("Choose up to six applications.");
    }
    update();
  };
  function select(ids) {
    for (const [id, entry] of entries) {
      if (entry.missing) {
        entry.label.remove();
        entries.delete(id);
      }
    }
    for (const id of ids) {
      if (!entries.has(id))
        addChoice({ id, name: nameOf(id) + " (missing)" }, true);
    }
    for (const [id, { input }] of entries) input.checked = ids.includes(id);
    choices.scrollTop = 0;
    update();
  }
  select([]);
  $("#createSpace .primary").disabled = false;
  return { select, nameOf };
}
