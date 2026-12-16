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
  let tap = false,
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
      while (dialog.open && (dx || dy || scroll)) {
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
      dx += x * 1.8;
      dy += y * 1.8;
    }
    requestAnimationFrame(flush);
  };
  pad.onpointercancel = reset;
  pad.onpointerup = (e) => {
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
  const upload = $("#upload"),
    outbox = $("#outbox");
  upload.onsubmit = async (e) => {
    e.preventDefault();
    const file = upload.querySelector("input").files[0];
    const msg = $("#transferStatus");
    if (!file || !file.size || file.size > 50 * 1024 * 1024) {
      msg.textContent = "Select a nonempty file up to 50 MB.";
      return;
    }
    const button = upload.querySelector("button");
    button.disabled = true;
    msg.textContent = "Sending…";
    try {
      const result = await send("files", file, {
        "X-File-Name": encodeURIComponent(file.name),
        "Content-Type": "application/octet-stream",
      });
      msg.textContent = result.message;
      upload.reset();
    } catch (err) {
      msg.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  };
  async function refresh() {
    outbox.textContent = "Checking Outbox…";
    try {
      const { files } = await send("files");
      outbox.textContent = files.length
        ? ""
        : "Put files in the PC Outbox, then refresh.";
      for (const f of files) {
        const link = document.createElement("a");
        link.href = "/api/tools/files/" + encodeURIComponent(f.name);
        link.download = f.name;
        link.textContent = f.name + " · " + Math.ceil(f.size / 1024) + " KB ↓";
        outbox.append(link);
      }
    } catch (e) {
      outbox.textContent = e.message;
    }
  }
  $("#reloadFiles").onclick = refresh;
  $("[data-open=files]").addEventListener("click", refresh);
  const storageKey = "nexus.workspaces.v2";
  let spaces = [
    { name: "Development", apps: ["vscode", "chrome", "terminal"] },
    { name: "Study", apps: ["notepad", "calculator"] },
  ];
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (Array.isArray(saved)) spaces = saved;
  } catch {}
  function saveSpaces(next) {
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      spaces = next;
      render();
      return true;
    } catch {
      notify("Allow browser storage to save workspaces.");
      return false;
    }
  }
  function render() {
    const list = $("#savedSpaces");
    list.replaceChildren();
    spaces.forEach(({ name, apps }, index) => {
      const row = document.createElement("div"),
        run = document.createElement("button"),
        remove = document.createElement("button");
      row.className = "row";
      run.textContent = "▶ " + name + " · " + apps.length;
      run.title = apps.join(", ");
      run.onclick = async () => {
        run.disabled = true;
        try {
          notify(
            (
              await send(
                "workspace",
                new URLSearchParams(apps.map((id) => ["app", id])),
              )
            ).message,
          );
        } catch (e) {
          notify(e.message);
        } finally {
          run.disabled = false;
        }
      };
      remove.textContent = "Remove";
      remove.onclick = () => {
        if (confirm("Remove " + name + " from this browser?"))
          saveSpaces(spaces.filter((_, i) => i !== index));
      };
      row.append(run, remove);
      list.append(row);
    });
  }
  $("#createSpace").onsubmit = (e) => {
    e.preventDefault();
    const name = $("#spaceName").value.trim(),
      apps = all(".choices input:checked").map((b) => b.value);
    if (!name || !apps.length || apps.length > 6)
      return notify("Enter a name and select 1–6 apps.");
    if (spaces.some((s) => s.name.toLowerCase() === name.toLowerCase()))
      return notify("Choose a different workspace name.");
    if (saveSpaces([...spaces, { name, apps }])) e.target.reset();
  };
  render();
})();
