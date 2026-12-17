const $ = (s) => document.querySelector(s);
const all = (s) => [...document.querySelectorAll(s)];
const dialog = $("dialog");
let toastTimer;
function notify(message) {
  const toast = $("#toast");
  (dialog.open ? dialog : document.body).append(toast);
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toast.hidden = true), 3200);
}
async function api(path, fields) {
  const options = { cache: "no-store", signal: AbortSignal.timeout(10000) };
  if (fields && disconnected)
    throw Error("PC unavailable. Wait for reconnection.");
  if (fields) {
    options.method = "POST";
    options.body = new URLSearchParams({
      ...fields,
      csrf_token: $("[name=csrf-token]").content,
    });
  }
  const response = await fetch("/api/" + path, options);
  if (response.status === 401) location.replace("/pair");
  const data = await response
    .json()
    .catch(() => ({ error: "Session expired. Reload the dashboard." }));
  if (!response.ok || data.error || data.success === false)
    throw Error(data.message || data.error || "Command failed");
  return data;
}
const titles = Object.fromEntries(
  all("#sidebar nav button, .dock button").map((b) => [
    b.dataset.open,
    b.textContent.trim(),
  ]),
);
function openPanel(id) {
  $("#sidebar").classList.remove("open");
  if (id === "confirm" || id === "help") {
    $("#confirm").hidden = id !== "confirm";
    $("#help").hidden = id !== "help";
    $("#title").textContent =
      id === "help" ? "Dashboard help" : "Confirm action";
    dialog.showModal();
  } else {
    if (id === "power") id = "home";
    if (location.hash === "#" + id) route();
    else location.hash = id;
  }
}
const slots = [
  ["media", "player", "audio"],
  ["displays", "displaySlot", "screens"],
].map(([widget, slot, page]) => {
  const el = $("#" + widget),
    marker = document.createComment(widget);
  el.before(marker);
  return { el, marker, page, slot: $("#" + slot) };
});
function route() {
  const id = Object.hasOwn(titles, location.hash.slice(1))
    ? location.hash.slice(1)
    : "home";
  document.body.dataset.page = id;
  $("#home").hidden = id !== "home";
  $("#pages").hidden = id === "home";
  for (const section of all("#pages > div")) section.hidden = section.id !== id;
  for (const { el, marker, page, slot } of slots) {
    if (page === id) {
      slot.append(el);
      el.hidden = false;
    } else {
      marker.after(el);
      el.hidden = !$("#custom input[type=checkbox][value=" + el.id + "]").checked;
    }
  }
  for (const b of all("nav button")) {
    const current =
      b.dataset.open === id ||
      (b.dataset.open === "more" &&
        !["home", "remote", "files", "spaces"].includes(id));
    b.classList.toggle("active", current);
    if (current) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  $("h1").textContent = titles[id];
  document.title = titles[id] + " · NEXUS";
  window.scrollTo(0, 0);
  redraw();
  document.dispatchEvent(new CustomEvent("navigate", { detail: id }));
}
window.addEventListener("hashchange", route);
$("#menu").onclick = () => $("#sidebar").classList.add("open");
$("#close").onclick = () => dialog.close();
dialog.onclose = () => ($("#toast").hidden = true);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") $("#sidebar").classList.remove("open");
});
document.addEventListener(
  "click",
  (e) => {
    if (
      $("#sidebar").classList.contains("open") &&
      !e.target.closest("aside,#menu")
    ) {
      $("#sidebar").classList.remove("open");
      e.preventDefault();
      e.stopPropagation();
    }
  },
  true,
);
all("[data-open]").forEach(
  (b) => (b.onclick = () => openPanel(b.dataset.open)),
);
const boxes = all("#custom input[type=checkbox]");
function save() {
  for (const box of boxes) $("#" + box.value).hidden = !box.checked;
  try {
    localStorage.setItem(
      "nexus.hidden",
      JSON.stringify(boxes.filter((b) => !b.checked).map((b) => b.value)),
    );
  } catch {}
  redraw();
}
try {
  const hidden = JSON.parse(localStorage.getItem("nexus.hidden") || "[]");
  for (const box of boxes) box.checked = !hidden.includes(box.value);
} catch {}
for(const box of boxes)box.addEventListener("change",save);

const series = { cpu: [], gpu: [], net: [], ram: [], storage: [] };
function chart(canvas, keys) {
  if (!canvas) return;
  const w = canvas.clientWidth,
    h = canvas.clientHeight;
  if (!w || !h) return;
  const scale = devicePixelRatio;
  canvas.width = w * scale;
  canvas.height = h * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  for (const key of keys) {
    const points = series[key];
    if (!points.length) continue;
    const color = getComputedStyle($(".plot ." + key))
      .getPropertyValue("--c")
      .trim();
    const peak = key === "net" ? Math.max(0.01, ...points) * 1.1 : 100;
    const coords = points.map((v, i) => [
      (w * i) / Math.max(1, points.length - 1),
      h - 3 - ((h - 6) * v) / peak,
    ]);
    if (points.length === 1) coords.push([w, coords[0][1]]);
    ctx.beginPath();
    for (const [i, [x, y]] of coords.entries()) {
      if (!i) {
        ctx.moveTo(x, y);
        continue;
      }
      const [px, py] = coords[i - 1],
        mid = (x + px) / 2;
      ctx.bezierCurveTo(mid, py, mid, y, x, y);
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.8;
    ctx.stroke();
    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    const gradient = ctx.createLinearGradient(0, 0, 0, h);
    gradient.addColorStop(0, color + (keys.length === 1 ? "75" : "32"));
    gradient.addColorStop(1, color + "04");
    ctx.fillStyle = gradient;
    ctx.fill();
  }
}
function redraw() {
  for (const id in series) chart($("#" + id + " canvas"), [id]);
  for (const c of all(".plot canvas,#stats canvas"))
    chart(c, Object.keys(series));
}
window.addEventListener("resize", redraw);
save();
let previous,
  disconnected = false;
async function system() {
  const state = $("#state");
  try {
    const data = await api("system");
    const elapsed = previous ? data.sample_time - previous.sample_time : 0;
    const net =
      elapsed > 0
        ? Math.max(
            0,
            (data.network_bytes - previous.network_bytes) / elapsed / 1e6,
          )
        : null;
    if (disconnected) {
      disconnected = false;
      $("#offline").hidden = true;
      for (const points of Object.values(series)) points.length = 0;
      screens();
      notify("Reconnected");
    }
    previous = data;
    state.textContent = "Connected to";
    state.style.setProperty("--c", "#30e079");
    $("#host").textContent = data.host;
    $("#device").textContent = "Connected to " + data.host;
    $("#details").textContent =
      data.cpu_cores +
      " cores · " +
      data.cpu_threads +
      " threads" +
      (data.battery == null
        ? ""
        : " · Battery " +
          Math.round(data.battery) +
          "%" +
          (data.charging ? " · Plugged in" : ""));
    for (const key in series) {
      const v = key === "net" ? net : data[key];
      if (!Number.isFinite(v)) {
        series[key].length = 0;
        $("#val-" + key).textContent = "—";
        if (key !== "net") $("#" + key + " b").textContent = "—";
        continue;
      }
      const points = series[key];
      points.push(v);
      if (points.length > 60) points.shift();
      const label =
        key === "net"
          ? v < 1
            ? Math.round(v * 1000) + " KB"
            : Number(v.toFixed(1)) + " MB"
          : Math.round(v) + "%";
      if (key !== "net") $("#" + key + " b").textContent = label;
      $("#val-" + key).textContent = label + (key === "net" ? "/s" : "");
    }
    $("#cpu small").textContent = data.cpu_threads + " threads";
    $("#gpu small").textContent =
      data.gpu == null ? "Awaiting counters" : "Busiest engine";
    for (const id of ["ram", "storage"])
      $("#" + id + " small").textContent =
        Number(data[id + "_used"].toFixed(1)) +
        " / " +
        Math.round(data[id + "_total"]) +
        " GB";
    redraw();
  } catch {
    disconnected = true;
    $("#offline").hidden = false;
    previous = null;
    state.textContent = "Disconnected";
    state.style.setProperty("--c", "#ff7777");
    $("#device").textContent = "PC unavailable";
    for (const b of all("article b,.plot b")) b.textContent = "—";
    for (const small of all("article small"))
      small.textContent = "Reconnecting…";
  }
}
function paint(input, value) {
  input.value = value;
  input.style.setProperty(
    "--fill",
    ((input.value - input.min) / (input.max - input.min)) * 100 + "%",
  );
  input.nextElementSibling.textContent = value + "%";
}
const volume = $("#volume");
let editing = false,
  audioVersion = 0;
function audio(data) {
  volume.disabled = false;
  paint(volume, data.volume);
  $("#sound").textContent = data.muted ? "Muted" : "Windows audio output";
  $("[data-media=mute] use").setAttribute(
    "href",
    "/static/dashboard.svg#" + (data.muted ? "volume-x" : "volume-2"),
  );
}
async function readAudio() {
  const version = audioVersion;
  try {
    const data = await api("media");
    if (!editing && version === audioVersion) audio(data);
  } catch {
    $("#sound").textContent = "Audio unavailable";
    volume.disabled = true;
  }
}
async function sendMedia(action, value = "") {
  const version = ++audioVersion;
  try {
    const data = await api("media/control", { action, value });
    if (version === audioVersion) audio(data);
  } catch (e) {
    notify(e.message);
    readAudio();
  }
}
volume.oninput = () => {
  editing = true;
  paint(volume, volume.value);
};
volume.onchange = async () => {
  await sendMedia("set_volume", volume.value);
  editing = false;
};
volume.onpointercancel = () => (editing = false);
all("[data-media]").forEach(
  (b) => (b.onclick = () => sendMedia(b.dataset.media)),
);
function symbol(name) {
  const svg = $(".pc svg").cloneNode(true);
  svg
    .querySelector("use")
    .setAttribute("href", "/static/dashboard.svg#" + name);
  return svg;
}
async function screens() {
  const list = $("#screensList"),
    lights = $("#brightness");
  try {
    const data = await api("displays");
    list.replaceChildren();
    for (const d of data.displays.sort(
      (a, b) => Number(b.primary) - Number(a.primary),
    )) {
      const card = document.createElement("div"),
        info = document.createElement("div"),
        sub = document.createElement("small");
      card.className = "screen";
      sub.textContent = d.primary ? "Primary" : "Display " + d.id;
      info.append(d.width + " × " + d.height, sub);
      card.append(symbol("monitor"), info);
      list.append(card);
    }
    if (!data.count) list.textContent = "No displays detected";
  } catch {
    list.textContent = "Displays unavailable";
  }
  try {
    const data = await api("brightness");
    lights.replaceChildren();
    for (const m of data.monitors) {
      if (m.brightness == null) continue;
      const row = document.createElement("div"),
        input = document.createElement("input");
      row.className = "slider";
      input.type = "range";
      input.min = 10;
      input.max = 100;
      input.setAttribute("aria-label", "Brightness for " + m.name);
      row.append(symbol("sun"), input, document.createElement("output"));
      if (data.monitors.length > 1) {
        const name = document.createElement("small");
        name.textContent = m.name;
        lights.append(name);
      }
      lights.append(row);
      paint(input, m.brightness);
      input.oninput = () => paint(input, input.value);
      input.onchange = async () => {
        input.disabled = true;
        try {
          const result = await api("brightness/control", {
            monitor_id: m.id,
            value: input.value,
          });
          m.brightness = result.brightness;
        } catch (e) {
          notify(e.message);
        } finally {
          paint(input, m.brightness);
          input.disabled = false;
        }
      };
    }
    if (!lights.children.length) lights.textContent = "Brightness unsupported";
  } catch {
    lights.textContent = "Brightness unavailable";
  }
}
$("#refresh").onclick = () => {
  screens();
};
async function command(path, fields) {
  try {
    const data = await api(path, fields);
    notify(data.message);
    if (path === "displays/control") setTimeout(screens, 1800);
  } catch (e) {
    notify(e.message);
  }
}
for (const b of all("[data-app]"))
  b.onclick = () => command("launch", { app_id: b.dataset.app });
for (const b of all("[data-window]"))
  b.onclick = () => command("windows/control", { action: b.dataset.window });
for (const b of all("[data-mode]"))
  b.onclick = () => command("displays/control", { mode: b.dataset.mode });
for (const b of all("[data-power]"))
  b.onclick = () => {
    const action = b.dataset.power;
    $("#warning").textContent =
      b.textContent.trim() +
      " on " +
      $("#host").textContent +
      "? " +
      (["restart", "shutdown"].includes(action)
        ? "Save your work first. Unsaved changes may be lost."
        : "Your remote connection may be interrupted.");
    $("#approve").textContent = b.textContent;
    $("#approve").onclick = () => {
      dialog.close();
      command("power", { action, confirm: action });
    };
    openPanel("confirm");
  };
let timer,
  pending = false,
  delay = 2000;
async function poll() {
  if (pending) return;
  clearTimeout(timer);
  if (document.hidden) return;
  pending = true;
  try {
    await Promise.all([system(), readAudio()]);
  } finally {
    pending = false;
    delay = disconnected ? Math.min(delay * 1.5, 15000) : 2000;
    timer = setTimeout(poll, delay);
  }
}
window.addEventListener("online", poll);
document.addEventListener("visibilitychange", poll);
window.addEventListener("pageshow", poll);
screens();
poll();
