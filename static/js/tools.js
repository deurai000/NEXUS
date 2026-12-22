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
  async function permissions() {
    try {
      const p = await send("permissions");
      const labels = {
        input: "Remote input",
        files: "File sharing",
        clipboard: "Clipboard",
        power: "PC power controls",
        projection: "Display projection",
      };
      if ($("#permissions"))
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
  if (["remote", "files", "settings"].includes(page)) {
    permissions();
    window.addEventListener("nexus-reconnected", permissions);
  }
  if (page === "presentation") setupPresentation(send);
  if (page === "remote") {
    const pad = $("#pad"), status = $("#remoteStatus");
    const pointers = new Map(), pending = [];
    let dragging = false, scrolling = false, tap = false, started = 0;
    let dx = 0, dy = 0, wheel = 0, busy = false, generation = 0;

    function setDrag(on) {
      dragging = on;
      $("#drag").setAttribute("aria-pressed", String(on));
      $("#gesture").textContent = on
        ? "Swipe and release to drop"
        : "Slide to move · Tap to click";
    }
    function resetGesture() {
      pointers.clear();
      tap = scrolling = false;
      dx = dy = wheel = 0;
      if (dragging) setDrag(false);
    }
    const keyboard = $("#keyboard"), keyStatus = $("#keyStatus");
    const combinations = JSON.parse(keyboard.dataset.combinations);
    const modifiers = all("[data-modifier]"), special = all("[data-special]");
    const selected = new Set();
    const prefix = () => modifiers.map(b => b.dataset.modifier)
      .filter(name => selected.has(name)).join("+");

    function showModifiers() {
      const chord = prefix();
      for (const b of modifiers) {
        const name = b.dataset.modifier;
        b.setAttribute("aria-pressed", String(selected.has(name)));
        b.disabled = !selected.has(name) && !!chord &&
          (name === "alt" || selected.has("alt"));
      }
      for (const b of special)
        b.disabled = !!chord && !combinations[chord].includes(b.dataset.special);
      keyStatus.textContent = chord
        ? chord.toUpperCase().replace("+", " + ") + " · Choose a key or tap again to cancel"
        : "";
    }
    function clearModifiers() {
      selected.clear();
      showModifiers();
    }
    function cancel() {
      generation++;
      resetGesture();
      pending.length = 0;
      $("#sendText").disabled = false;
      if (selected.size) clearModifiers();
    }
    dialog.addEventListener("close", () => {
      cancel();
      $("#typed").value = "";
      status.textContent = "";
    });
    document.addEventListener("visibilitychange", cancel);
    window.addEventListener("pagehide", cancel);
    window.addEventListener("nexus-disconnected", cancel);

    async function input(action, fields, feedback) {
      if (disconnected || document.hidden) return false;
      const current = generation;
      try {
        await send("input", new URLSearchParams({ action, ...fields }));
        if (current !== generation) return false;
        feedback.textContent = action === "text" ? "Text sent" : "";
        return true;
      } catch (e) {
        if (current === generation) feedback.textContent = e.message;
        return false;
      }
    }

    // Keep clicks behind motion, merging adjacent samples while a request is in flight.
    const bounded = (n) => Math.max(-512, Math.min(512, n));
    async function flush() {
      if (busy) return;
      busy = true;
      try {
        while (pending.length) {
          const item = pending[0], current = generation;
          let { action, x, y } = item;
          if (action === "move" || action === "scroll") {
            x = bounded(x);
            y = bounded(y);
            item.x -= x;
            item.y -= y;
          }
          if (action === "drag" || (!item.x && !item.y)) pending.shift();
          const fields = item.fields ?? (action === "scroll" ? { y } : x || y ? { x, y } : {});
          const ok = await input(action, fields, item.feedback);
          if (current !== generation) continue;
          if (!ok) {
            cancel();
          } else if (action === "text") {
            $("#sendText").disabled = false;
            if ($("#typed").value === fields.text) $("#typed").value = "";
          }
        }
      } finally {
        busy = false;
      }
    }
    function enqueue(action, x = 0, y = 0, fields, feedback = status) {
      if (disconnected || document.hidden) return;
      const last = pending.at(-1);
      if (last?.action === action && (action === "move" || action === "scroll")) {
        last.x += x;
        last.y += y;
        if (!last.x && !last.y) {
          pending.pop();
          return;
        }
      } else {
        pending.push({ action, x, y, fields, feedback });
      }
      const tail = pending.at(-1);
      if (pending.length > 12 || Math.max(Math.abs(tail.x), Math.abs(tail.y)) > 4096) {
        cancel();
        feedback.textContent = "Input cancelled. Try a shorter gesture or wait for the connection.";
        return;
      }
      flush();
    }

    pad.oncontextmenu = (e) => e.preventDefault();
    pad.onpointerdown = (e) => {
      if (disconnected || document.hidden || e.button !== 0) return;
      if (pointers.size >= 2 || (pointers.size && (dragging || scrolling))) {
        cancel();
        return;
      }
      pad.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, travel: 0 });
      if (pointers.size === 1) {
        tap = true;
        started = performance.now();
      } else {
        scrolling = true;
        dx = dy = 0;
      }
    };
    pad.onpointermove = (e) => {
      const p = pointers.get(e.pointerId);
      if (!p || (scrolling && pointers.size < 2)) return;
      const x = e.clientX - p.x, y = e.clientY - p.y;
      p.x = e.clientX;
      p.y = e.clientY;
      p.travel += Math.hypot(x, y);
      if (p.travel > 5) tap = false;
      if (scrolling) {
        wheel += y * 3;
        if (!tap && Math.trunc(wheel)) {
          const amount = Math.trunc(wheel);
          wheel -= amount;
          enqueue("scroll", 0, amount);
        }
        return;
      }
      dx += x * Number(speed.value);
      dy += y * Number(speed.value);
      if (tap || dragging) return;
      const mx = Math.trunc(dx), my = Math.trunc(dy);
      dx -= mx;
      dy -= my;
      if (mx || my) enqueue("move", mx, my);
    };
    pad.onpointercancel = cancel;
    pad.onlostpointercapture = (e) => {
      if (pointers.has(e.pointerId)) cancel();
    };
    pad.onpointerup = (e) => {
      if (!pointers.delete(e.pointerId) || pointers.size) return;
      if (dragging) {
        const x = Math.round(dx), y = Math.round(dy);
        if (!tap && (x || y)) enqueue("drag", x, y);
      } else if (tap && performance.now() - started < 350) {
        enqueue(scrolling ? "secondary" : "click");
      }
      resetGesture();
    };
    function keypress(action, fields = {}) {
      clearModifiers();
      enqueue(action, 0, 0, fields, keyStatus);
    }
    for (const b of modifiers) {
      b.onclick = () => {
        if (disconnected || document.hidden) return;
        const name = b.dataset.modifier;
        if (selected.has(name)) selected.delete(name);
        else selected.add(name);
        showModifiers();
      };
    }
    for (const b of special) {
      b.onclick = () => keypress([prefix(), b.dataset.special].filter(Boolean).join("+"));
    }
    all("[data-key]").forEach((b) => {
      const key = b.dataset.key;
      b.onclick = () => b.closest("#keyboard") ? keypress(key) : enqueue(key);
    });
    $("#typeForm").onsubmit = (e) => {
      e.preventDefault();
      const submit = $("#sendText");
      if (submit.disabled || disconnected || document.hidden) return;
      submit.disabled = true;
      keypress("text", { text: $("#typed").value });
    };
    const speed = $("#speed");
    speed.value = read("speed", 1.8);
    speed.oninput = () => {
      speed.nextElementSibling.textContent = speed.value + "×";
      speed.style.setProperty(
        "--fill",
        ((speed.value - 0.5) / 3.5) * 100 + "%",
      );
    };
    speed.onchange = () => store("speed", speed.value);
    speed.oninput();
    function expand(on) {
      clearModifiers();
      document.body.classList.toggle("focus", on);
      $("#focusPad").textContent = on ? "Exit" : "Expand";
    }
    $("#focusPad").onclick = () =>
      expand(!document.body.classList.contains("focus"));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") expand(false);
    });
    $("#drag").onclick = () => {
      const enable = !dragging && !disconnected;
      resetGesture();
      setDrag(enable);
    };
  }
  if (page === "allapps") setupApplications(read, store);
  if (page === "audio") {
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
    outputs();
    window.addEventListener("nexus-reconnected", () => outputs());
  }
  if (page === "files") {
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
    window.addEventListener("nexus-reconnected", refresh);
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
    refresh();
  }
  if (page === "spaces") loadAppCatalog(setupWorkspaces);
  function setupWorkspaces(catalog, limited) {
    const { select, nameOf, ordered } = workspacePicker(catalog, limited);
    const colors = {
      Violet: "#c1a4ff",
      Orange: "#ffb567",
      Green: "#72edb6",
      Blue: "#79baff",
      Pink: "#ff96cb",
    };
    const defaults = [
      {
        name: "Development",
        apps: ["vscode", "chrome", "terminal"],
        icon: "code-xml",
        color: "Blue",
      },
      { name: "Study", apps: ["notepad", "calculator"], icon: "notebook-pen" },
    ];
    const installed = new Set(catalog.map((app) => app.id));
    let spaces = read(
      "workspaces.v2",
      defaults.filter((space) => space.apps.every((id) => installed.has(id))),
    );
    const form = $("#createSpace"),
      fields = ["spaceName", "spaceIcon", "spaceColor"],
      runStatus = $("#runStatus");
    let editing = -1,
      active = null;
    function edit(i) {
      editing = i;
      form.reset();
      $("#editorTitle").textContent =
        i < 0 ? "New workspace" : "Edit workspace";
      select(i < 0 ? [] : spaces[i].apps);
      if (i < 0) return;
      const s = spaces[i];
      const values = [s.name, s.icon || "layers", s.color || "Violet"];
      fields.forEach((id, j) => ($("#" + id).value = values[j]));
      form.scrollIntoView({ block: "start" });
    }
    async function run(s) {
      if (active) return notify("A workspace is already starting.");
      if (!limited && s.apps.some(id => !installed.has(id)))
        return notify("Edit this workspace to replace missing apps before launching.");
      const state = (active = { cancel: false });
      const errors = [];
      $("#cancelRun").hidden = false;
      runStatus.textContent = "Starting " + s.name;
      try {
        for (const [i, app] of s.apps.entries()) {
          if (state.cancel) break;
          runStatus.textContent =
            "Opening " + nameOf(app) + " · " + (i + 1) + " / " + s.apps.length;
          try {
            await api("launch", { app_id: app });
          } catch {
            errors.push(nameOf(app));
          }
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
      b.title = s.apps.map(nameOf).join(", ");
      b.onclick = () => run(s);
      return b;
    }
    function render() {
      const list = $("#savedSpaces");
      list.replaceChildren();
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
        detail.textContent = s.apps.map(nameOf).join(" · ");
        list.append(row, detail);
      });
    }
    $("#cancelEdit").onclick = () => edit(-1);
    form.onsubmit = (e) => {
      e.preventDefault();
      const [raw, icon, color] = fields.map((id) => $("#" + id).value);
      const name = raw.trim();
      const apps = ordered();
      if (!limited && apps.some(id => !installed.has(id)))
        return notify("Remove missing apps before saving.");
      if (!name || !apps.length || apps.length > 6)
        return notify("Enter a name and select 1–6 apps.");
      if (
        spaces.some(
          (s, i) =>
            editing !== i && s.name.toLowerCase() === name.toLowerCase(),
        )
      )
        return notify("Choose another name.");
      const next = spaces.slice();
      next[editing < 0 ? next.length : editing] = {
        ...spaces[editing],
        name,
        icon,
        color,
        apps,
      };
      persist(next);
      $("#savedSpaces").scrollIntoView();
    };
    render();
    const draft = takeWorkspaceDraft();
    if (draft.length) {
      select(draft);
      form.scrollIntoView({ block: "start" });
      $("#spaceName").focus({ preventScroll: true });
    }
  }
})();
