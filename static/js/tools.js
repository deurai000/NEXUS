(() => {
  async function send(path, body, headers = {}) {
    const r = await fetch("/api/tools/" + path, {
      method: body ? "POST" : "GET",
      body,
      headers: { "X-CSRF-Token": $("[name=csrf-token]").content, ...headers },
      cache: "no-store",
      signal: AbortSignal.timeout(path === "files" ? 120000 : 5000),
    });
    if (r.status === 401) location.replace("/pair");
    if (r.status === 204) return;
    const result = await r
      .json()
      .catch(() => ({ error: "Reload the dashboard and try again." }));
    if (!r.ok) throw Error(result.error || "Action unavailable");
    return result;
  }
  const pad = $("#pad"),
    pointers = new Map();
  let dragging = false,
    tap = false,
    started = 0,
    dx = 0,
    dy = 0,
    scroll = 0,
    busy = false;
  const status = $("#remoteStatus");
  async function input(action, fields = {}) {
    try {
      await send("input", new URLSearchParams({ action, ...fields }));
      status.textContent = action === "text" ? "Text sent" : "";
      return true;
    } catch (e) {
      status.textContent = e.message;
      return false;
    }
  }
  function reset() {
    pointers.clear();
    tap = false;
    dx = dy = scroll = 0;
  }
  dialog.addEventListener("close", () => {
    reset();
    $("#typed").value = "";
    status.textContent = "";
  });
  document.addEventListener("visibilitychange", reset);
  const bounded = (n) => Math.max(-512, Math.min(512, Math.round(n)));
  async function flush() {
    if (busy) return;
    busy = true;
    try {
      while (!$("#remote").hidden && (dx || dy || scroll)) {
        const x = bounded(dx),
          y = bounded(dy),
          wheel = bounded(scroll);
        dx = dy = scroll = 0;
        const ok = wheel
          ? await input("scroll", { y: wheel })
          : await input("move", { x, y });
        if (!ok) {
          reset();
          break;
        }
      }
    } finally {
      busy = false;
    }
  }
  pad.oncontextmenu = (e) => e.preventDefault();
  pad.onpointerdown = (e) => {
    pad.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, travel: 0 });
    tap = pointers.size === 1;
    started = performance.now();
  };
  pad.onpointermove = (e) => {
    const p = pointers.get(e.pointerId);
    if (!p) return;
    const x = e.clientX - p.x,
      y = e.clientY - p.y;
    p.x = e.clientX;
    p.y = e.clientY;
    p.travel += Math.hypot(x, y);
    if (p.travel > 5) tap = false;
    if (pointers.size > 1) scroll += y * 3;
    else if (!tap) {
      dx += x * Number(speed.value);
      dy += y * Number(speed.value);
    }
    if (!dragging) flush();
  };
  pad.onpointercancel = reset;
  pad.onpointerup = (e) => {
    if (dragging) {
      if (dx || dy) input("drag", { x: Math.round(dx), y: Math.round(dy) });
      $("#drag").click();
      return;
    }
    if (
      pointers.delete(e.pointerId) &&
      tap &&
      performance.now() - started < 350
    )
      input("click");
    tap = false;
  };
  all("[data-key]").forEach((b) => (b.onclick = () => input(b.dataset.key)));
  $("#typeForm").onsubmit = async (e) => {
    e.preventDefault();
    const text = $("#typed");
    const value = text.value;
    if ((await input("text", { text: value })) && value === text.value)
      text.value = "";
  };
  function read(key, fallback) {
    try {
      return JSON.parse(localStorage.getItem("nexus." + key)) ?? fallback;
    } catch {
      return fallback;
    }
  }
  function store(key, value) {
    try {
      localStorage.setItem("nexus." + key, JSON.stringify(value));
      return true;
    } catch {
      notify("Browser storage unavailable.");
      return false;
    }
  }
  const speed = $("#speed");
  speed.value = read("speed", 1.8);
  speed.oninput = () => {
    speed.nextElementSibling.textContent = speed.value + "×";
    speed.style.setProperty("--fill", ((speed.value - 0.5) / 3.5) * 100 + "%");
  };
  speed.onchange = () => store("speed", speed.value);
  speed.oninput();
  function expand(on) {
    document.body.classList.toggle("focus", on);
    $("#focusPad").textContent = on ? "Exit" : "Expand";
  }
  $("#focusPad").onclick = () =>
    expand(!document.body.classList.contains("focus"));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") expand(false);
  });
  $("#drag").onclick = () => {
    reset();
    dragging = !dragging;
    $("#drag").setAttribute("aria-pressed", String(dragging));
    $("#gesture").textContent = dragging
      ? "Swipe and release to drop"
      : "Slide to move · Tap to click";
  };
  const favorites = all("#favorites input");
  const initial = read(
    "favorites",
    favorites.slice(0, 8).map((b) => b.value),
  );
  function renderFavorites() {
    const dest = $("#apps .apps");
    dest.replaceChildren();
    for (const box of favorites.filter((b) => b.checked)) {
      const b = $('#allapps [data-app="' + box.value + '"]').cloneNode(true);
      b.onclick = () => command("launch", { app_id: box.value });
      dest.append(b);
    }
    if (!dest.children.length)
      dest.textContent = "Choose favorites in Applications.";
  }
  favorites.forEach((box) => {
    box.checked = initial.includes(box.value);
    box.onchange = () => {
      const selected = favorites.filter((b) => b.checked);
      if (selected.length > 8) {
        box.checked = false;
        return notify("Choose up to eight favorites.");
      }
      store(
        "favorites",
        selected.map((b) => b.value),
      );
      renderFavorites();
    };
  });
  renderFavorites();
  async function outputs(id) {
    const select = $("#outputDevice");
    try {
      const result = await send(
        "outputs",
        id ? new URLSearchParams({ device: id }) : null,
      );
      select.replaceChildren();
      for (const [value, label] of Object.entries(result.choices))
        select.add(new Option(label, value, false, value === result.current));
      readAudio();
    } catch (e) {
      notify(e.message);
      select.replaceChildren(new Option("Refresh audio devices", ""));
    }
  }
  $("#outputDevice").onchange = (e) => outputs(e.target.value);
  $("#loadAudio").onclick = () => outputs();
  async function permissions() {
    try {
      const p = await send("permissions");
      const labels = {
        input: "Remote input",
        files: "File sharing",
        clipboard: "Clipboard",
      };
      $("#permissions").textContent = Object.keys(labels)
        .map((k) => labels[k] + (p[k] ? " enabled" : " off"))
        .join(" · ");
      for (const el of all("[data-access]"))
        el.textContent = p[el.dataset.access]
          ? ""
          : "Off · Enable " +
            labels[el.dataset.access] +
            " in NEXUS Control before starting the server.";
    } catch (e) {
      notify(e.message);
    }
  }
  const upload = $("#upload"),
    outbox = $("#outbox"),
    progress = $("#progress"),
    message = $("#transferStatus");
  let history = read("transfers", []);
  function log(name, result) {
    if (name) {
      history.unshift({ name, result, time: new Date().toLocaleString() });
      history.length = Math.min(30, history.length);
      store("transfers", history);
    }
    const list = $("#history");
    list.replaceChildren();
    for (const entry of history) {
      const row = document.createElement("div"),
        info = document.createElement("small");
      info.textContent = entry.result + " · " + entry.time;
      row.append(entry.name, info);
      list.append(row);
    }
    if (!history.length) list.textContent = "No transfers yet.";
  }
  log();
  $("#clearLog").onclick = () => {
    history = [];
    store("transfers", []);
    log();
  };
  let transferring = false;
  function transfer(file, up, index, total) {
    return new Promise((resolve, reject) => {
      const x = new XMLHttpRequest();
      const encoded = encodeURIComponent(file.name);
      x.open(
        up ? "POST" : "GET",
        "/api/tools/files" + (up ? "" : "/" + encoded),
      );
      x.timeout = 180000;
      if (up) {
        x.setRequestHeader("X-CSRF-Token", $("[name=csrf-token]").content);
        x.setRequestHeader("X-File-Name", encoded);
        x.setRequestHeader("Content-Type", "application/octet-stream");
      } else x.responseType = "blob";
      const tracker = up ? x.upload : x;
      progress.value = 0;
      message.textContent = index + " / " + total + " · " + file.name;
      tracker.onprogress = (e) => {
        if (e.lengthComputable) progress.value = (e.loaded / e.total) * 100;
      };
      x.onerror = x.ontimeout = () => reject(Error("Transfer interrupted"));
      x.onload = () => {
        if (x.status < 200 || x.status >= 300) {
          let msg = "Transfer failed";
          if (up) {
            try {
              msg = JSON.parse(x.responseText).error || msg;
            } catch {}
          }
          return reject(Error(msg));
        }
        if (!up) {
          const a = document.createElement("a");
          a.href = URL.createObjectURL(x.response);
          a.download = file.name;
          document.body.append(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(a.href), 60000);
        }
        resolve();
      };
      x.send(up ? file : null);
    });
  }
  async function queue(files, up) {
    if (transferring) return notify("A transfer is in progress.");
    transferring = true;
    progress.hidden = false;
    let ok = 0,
      errors = [];
    try {
      for (const [i, file] of files.entries()) {
        try {
          if (file.size > 52428800 || (!file.size && up))
            throw Error("Choose a nonempty file up to 50 MB");
          await transfer(file, up, i + 1, files.length);
          log(file.name, up ? "Sent" : "Received");
          ok++;
        } catch (e) {
          errors.push(e.message);
          log(file.name, e.message);
        }
      }
      message.textContent =
        ok + " of " + files.length + " transferred. " + (errors[0] || "");
      if (up && !errors.length) upload.reset();
    } finally {
      transferring = false;
      progress.hidden = true;
    }
  }
  upload.onsubmit = (e) => {
    e.preventDefault();
    queue([...upload.querySelector("input").files], true);
  };
  const drop = $("#dropzone");
  drop.ondragover = (e) => {
    e.preventDefault();
    drop.classList.add("over");
  };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.ondragleave();
    upload.querySelector("input").files = e.dataTransfer.files;
  };
  async function refresh() {
    outbox.textContent = "Checking Outbox…";
    try {
      const { files } = await send("files");
      outbox.textContent = files.length
        ? ""
        : "Add files to the PC Outbox and refresh.";
      for (const f of files) {
        const b = document.createElement("button");
        b.textContent = f.name + " · " + Math.ceil(f.size / 1024) + " KB ↓";
        b.onclick = () => queue([f], false);
        outbox.append(b);
      }
    } catch (e) {
      outbox.textContent = e.message;
    }
  }
  $("#reloadFiles").onclick = refresh;
  const clip = $("#clip");
  async function clipboard(action) {
    try {
      if (action === "copy") {
        await navigator.clipboard.writeText(clip.value);
        return notify("Copied here");
      }
      const result = await send(
        "clipboard",
        new URLSearchParams({
          action,
          text: action === "write" ? clip.value : "",
        }),
      );
      if (action === "read") {
        if (document.body.dataset.page === "files" && !document.hidden)
          clip.value = result.text;
      } else notify("PC clipboard updated");
    } catch (e) {
      notify(e.message);
    }
  }
  $("#readClip").onclick = () => clipboard("read");
  $("#pushClip").onclick = () => clipboard("write");
  $("#copyClip").onclick = () => clipboard("copy");
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clip.value = "";
  });
  const colors = {
    Violet: "#c1a4ff",
    Orange: "#ffb567",
    Green: "#72edb6",
    Blue: "#79baff",
    Pink: "#ff96cb",
  };
  let spaces = read("workspaces.v2", [
    {
      name: "Development",
      apps: ["vscode", "chrome", "terminal"],
      icon: "code-xml",
      color: "Blue",
    },
    { name: "Study", apps: ["notepad", "calculator"], icon: "notebook-pen" },
  ]);
  const form = $("#createSpace"),
    fields = [
      "spaceName",
      "spaceIcon",
      "spaceColor",
      "level",
      "light",
      "pause",
    ],
    runStatus = $("#runStatus");
  let editing = -1,
    active = null;
  function edit(i) {
    editing = i;
    form.reset();
    $("#editorTitle").textContent = i < 0 ? "New workspace" : "Edit workspace";
    if (i < 0) return;
    const s = spaces[i];
    const values = [
      s.name,
      s.icon || "layers",
      s.color || "Violet",
      s.volume ?? "",
      s.brightness ?? "",
      s.delay || 0,
    ];
    fields.forEach((id, j) => ($("#" + id).value = values[j]));
    all(".choices input[type=checkbox]")
      .filter((b) => form.contains(b))
      .forEach((b) => (b.checked = s.apps.includes(b.value)));
    form.scrollIntoView({ block: "start" });
  }
  async function run(s) {
    if (active) return notify("A workspace is already starting.");
    const state = (active = { cancel: false });
    const errors = [];
    $("#cancelRun").hidden = false;
    runStatus.textContent = "Starting " + s.name;
    try {
      if (s.volume != null && s.volume !== "")
        try {
          audio(
            await api("media/control", {
              action: "set_volume",
              value: s.volume,
            }),
          );
        } catch {
          errors.push("volume");
        }
      if (!state.cancel && s.brightness != null && s.brightness !== "")
        try {
          const monitors = (await api("brightness")).monitors.filter(
            (m) => m.brightness != null,
          );
          if (!monitors.length) throw Error();
          for (const m of monitors)
            if (!state.cancel)
              await api("brightness/control", {
                monitor_id: m.id,
                value: s.brightness,
              });
          screens();
        } catch {
          errors.push("brightness");
        }
      for (const [i, app] of s.apps.entries()) {
        if (state.cancel) break;
        runStatus.textContent =
          "Opening " + app + " · " + (i + 1) + " / " + s.apps.length;
        try {
          await api("launch", { app_id: app });
        } catch {
          errors.push(app);
        }
        if (i + 1 < s.apps.length && s.delay && !state.cancel)
          await new Promise((resolve) => {
            state.resume = resolve;
            setTimeout(resolve, Number(s.delay) * 1000);
          });
      }
    } finally {
      active = null;
      $("#cancelRun").hidden = true;
      runStatus.textContent = state.cancel
        ? "Workspace stopped"
        : errors.length
          ? "Unavailable: " + errors.join(", ")
          : s.name + " started";
      notify(runStatus.textContent);
    }
  }
  $("#cancelRun").onclick = () => {
    if (active) {
      active.cancel = true;
      active.resume?.();
    }
  };
  function persist(next) {
    if (store("workspaces.v2", next)) {
      spaces = next;
      edit(-1);
      render();
    }
  }
  function workspaceButton(s) {
    const b = document.createElement("button");
    b.className = "workspace";
    b.style.setProperty("--tint", colors[s.color] || colors.Violet);
    b.append(symbol(s.icon || "layers"), s.name);
    b.title = s.apps.join(", ");
    b.onclick = () => run(s);
    return b;
  }
  function render() {
    const list = $("#savedSpaces"),
      quick = $("#quickList");
    list.replaceChildren();
    quick.replaceChildren();
    spaces.forEach((s, i) => {
      const row = document.createElement("div"),
        change = document.createElement("button"),
        remove = document.createElement("button");
      row.className = "row";
      change.textContent = "Edit";
      remove.textContent = "Remove";
      change.onclick = () => edit(i);
      remove.onclick = () => {
        if (confirm("Remove " + s.name + "?"))
          persist(spaces.filter((_, j) => i !== j));
      };
      row.append(workspaceButton(s), change, remove);
      const detail = document.createElement("small");
      detail.textContent =
        s.apps.join(" · ") +
        (Number(s.delay) ? " · " + s.delay + "s delay" : "");
      list.append(row, detail);
      if (i < 4) quick.append(workspaceButton(s));
    });
    if (!spaces.length) quick.textContent = "Create your first workspace.";
  }
  $("#cancelEdit").onclick = () => edit(-1);
  form.onsubmit = (e) => {
    e.preventDefault();
    const [raw, icon, color, volume, brightness, delay] = fields.map(
      (id) => $("#" + id).value,
    );
    const name = raw.trim(),
      apps = all("#createSpace input:checked").map((b) => b.value);
    if (!name || !apps.length || apps.length > 6)
      return notify("Enter a name and select 1–6 apps.");
    if (
      spaces.some(
        (s, i) => editing !== i && s.name.toLowerCase() === name.toLowerCase(),
      )
    )
      return notify("Choose another name.");
    const next = spaces.slice();
    next[editing < 0 ? next.length : editing] = {
      name,
      icon,
      color,
      volume,
      brightness,
      delay,
      apps,
    };
    persist(next);
    $("#savedSpaces").scrollIntoView();
  };
  window.nexusSpaces = {
    list: () => spaces.slice(),
    import(space) {
      let name = space.name,
        count = 1;
      while (spaces.some((s) => s.name.toLowerCase() === name.toLowerCase())) {
        name = space.name.slice(0, 24) + " (" + ++count + ")";
      }
      persist([...spaces, { ...space, name }]);
      notify("Imported " + name);
    },
  };
  render();
  document.addEventListener("navigate", ({ detail: id }) => {
    reset();
    expand(false);
    clip.value = "";
    $("#typed").value = "";
    if (id === "files") refresh();
    if (id === "audio") outputs();
    if (id === "screens") screens();
    if (["files", "remote", "settings"].includes(id)) permissions();
  });
  route();
})();
