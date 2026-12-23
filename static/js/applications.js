// This file is loaded only by Applications and Workspaces.
async function loadAppCatalog(render) {
  const refresh = $("#scanApps");
  const status = $("#catalogStatus");
  let failed = false, retryWhenReady = false, loading = false;
  async function load(rescan) {
    if (loading) return;
    loading = true;
    refresh.disabled = true;
    status.hidden = false;
    status.textContent = "Finding apps on your PC…";
    try {
      const data = await api("applications", rescan ? {} : undefined);
      refresh.hidden = page === "spaces" && !data.limited;
      render(data.apps, data.limited, data.removable || []);
      failed = false;
    } catch (error) {
      failed = true;
      refresh.hidden = false;
      status.textContent =
        "Couldn't load applications. Check your connection and retry.";
      console.error(error);
    } finally {
      refresh.disabled = false;
      loading = false;
      const retry = failed && retryWhenReady;
      retryWhenReady = false;
      if (retry) await load(false);
    }
  }
  refresh.onclick = () => load(true);
  window.addEventListener("nexus-reconnected", () => {
    if (loading) retryWhenReady = true;
    else if (failed && !refresh.disabled) load(false);
  });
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

function searchText(value) {
  return value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

function matchesApp(app, query) {
  const alias = app.id.startsWith("app-") ? "" : app.id;
  const text = searchText(app.name + " " + alias);
  return searchText(query.trim()).split(/\s+/).every(word => text.includes(word));
}

function takeWorkspaceDraft() {
  if (location.hash !== "#new") return [];
  try {
    const key = "nexus.workspaceDraft";
    const ids = JSON.parse(sessionStorage.getItem(key));
    sessionStorage.removeItem(key);
    history.replaceState(null, "", location.pathname);
    if (Array.isArray(ids) && ids.length <= 6 && ids.every(id => typeof id === "string"))
      return [...new Set(ids)];
  } catch { /* A workspace can still be created manually. */ }
  return [];
}

function setupUninstall(apps) {
  const button = $("#uninstallMode");
  const panel = $("#uninstallPanel");
  const picker = $("#uninstallApp");
  const send = $("#requestRemoval");
  const progress = $("#removalStatus");
  picker.replaceChildren(new Option("Choose a Windows app", ""));
  for (const app of apps) {
    if (!app.web) picker.add(new Option(app.name, app.id));
  }
  button.hidden = !apps.length;
  if (!apps.length) {
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
  }
  button.onclick = () => {
    panel.hidden = !panel.hidden;
    button.setAttribute("aria-expanded", String(!panel.hidden));
    if (!panel.hidden) panel.scrollIntoView({ block: "nearest" });
  };
  picker.onchange = () => {
    send.disabled = !picker.value;
  };
  send.disabled = true;
  send.onclick = async () => {
    if (
      !picker.value ||
      !confirm(
        "Request removal of " +
          picker.selectedOptions[0].text +
          " from Windows? You must approve on the PC. App data may be lost.",
      )
    )
      return;
    send.disabled = picker.disabled = true;
    $("#newWorkspace").disabled = $("#editFavorites").disabled = $("#scanApps").disabled = true;
    progress.textContent = "Sending request…";
    try {
      const job = await api("uninstall", { app_id: picker.value });
      progress.textContent =
        "Approve in NEXUS Control on the PC within 90 seconds. Remote input is paused.";
      const messages = {
        completed:
          "Uninstaller finished. Refresh the list to check the result.",
        settings:
          "Finish removal on the PC in Settings → Installed apps, then refresh.",
        expired: "Request expired or the app changed. Try again.",
        declined: "Declined on the PC.",
        cancelled: "Uninstall cancelled.",
        failed:
          "Windows could not remove this app. Check Installed apps on your PC.",
      };
      for (let i = 0; i < 300; i++) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        const { status } = await api("uninstall/" + job.request_id);
        if (status === "pending") continue;
        if (status === "running") {
          progress.textContent =
            "Approved. Follow any Windows prompts on the PC.";
          continue;
        }
        progress.textContent =
          messages[status] || "Check the result on the PC.";
        if (status === "completed") setTimeout(() => $("#scanApps").click(), 0);
        return;
      }
      progress.textContent = "Check progress on the PC.";
    } catch (error) {
      progress.textContent = error.message + " Check the PC before retrying.";
    } finally {
      $("#newWorkspace").disabled = $("#editFavorites").disabled = $("#scanApps").disabled = false;
      picker.disabled = false;
      send.disabled = !picker.value;
    }
  };
}

function setupApplications(read, store) {
  const defaults = ["chrome", "vscode", "explorer", "notepad"];
  const saved = read("favorites", defaults);
  let favorites = new Set(Array.isArray(saved) ? saved : defaults);
  const search = $("#appSearch");
  const edit = $("#editFavorites");
  const refresh = $("#scanApps");
  loadAppCatalog((apps, limited, removable) => {
    if (limited) removable = [];
    setupUninstall(apps.filter((app) => removable.includes(app.id)));
    const groups = [$("#pinned"), $("#installed"), $("#web")];
    for (const group of groups) group.replaceChildren();
    const tiles = new Map();
    const lastLaunch = new Map();
    const available = new Set(apps.map((app) => app.id));
    if (!limited) {
      favorites = new Set(
        [...favorites].filter((id) => available.has(id)).slice(0, 8),
      );
    }
    const workspace = $("#newWorkspace"), next = $("#continueWorkspace");
    const selection = new Set();
    let editing = false, grouping = false;
    workspace.hidden = false;
    workspace.onclick = () => {
      if (refresh.disabled && !grouping) return;
      grouping = !grouping;
      selection.clear();
      workspace.textContent = grouping ? "Cancel" : "New workspace";
      workspace.setAttribute("aria-pressed", String(grouping));
      edit.hidden = refresh.disabled = grouping;
      next.hidden = !grouping;
      $("#uninstallMode").hidden = grouping || !removable.length;
      $("#uninstallMode").setAttribute("aria-expanded", "false");
      $("#uninstallPanel").hidden = true;
      search.value = "";
      arrange();
      window.scrollTo(0, 0);
    };
    next.onclick = () => {
      if (!grouping || !selection.size) return;
      try {
        sessionStorage.setItem("nexus.workspaceDraft", JSON.stringify([...selection]));
      } catch {
        return notify("Browser storage unavailable. Select apps in Workspaces instead.");
      }
      location.assign("/workspaces#new");
    };
    function arrange() {
      const query = search.value.trim().toLocaleLowerCase();
      next.disabled = !selection.size;
      let matches = 0;
      for (const app of apps) {
        const tile = tiles.get(app.id);
        tile.hidden = !matchesApp(app, query);
        if (!tile.hidden) matches++;
        const pinned = favorites.has(app.id);
        if (grouping) tile.setAttribute("aria-pressed", String(selection.has(app.id)));
        else if (editing) tile.setAttribute("aria-pressed", String(pinned));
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
      if (grouping) {
        $("#catalogStatus").textContent = selection.size + " / 6 · " +
          (matches ? "Tap apps in launch order" : "No matching apps");
        return;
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
      workspace.hidden = editing;
      edit.textContent = editing ? "Done" : "Edit favorites";
      edit.setAttribute("aria-pressed", String(editing));
      refresh.disabled = editing;
      $("#uninstallMode").hidden = editing || !removable.length;
      $("#uninstallPanel").hidden = true;
      $("#uninstallMode").setAttribute("aria-expanded", "false");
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
        if (grouping) {
          if (!selection.delete(app.id)) {
            if (selection.size >= 6) return notify("Choose up to six apps.");
            selection.add(app.id);
          }
          arrange();
          return;
        }
        if (editing) return toggle(app.id);
        const now = performance.now();
        if (tile.disabled || now - (lastLaunch.get(app.id) ?? -Infinity) < 750) return;
        lastLaunch.set(app.id, now);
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
  const order = new Set();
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
    $("#launchOrder").textContent = [...order].map(nameOf).join(" → ");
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
    if (event.target.checked) order.add(event.target.value);
    else order.delete(event.target.value);
    update();
  };
  function select(ids) {
    order.clear();
    for (const id of ids) order.add(id);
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
  return { select, nameOf, ordered: () => [...order] };
}
