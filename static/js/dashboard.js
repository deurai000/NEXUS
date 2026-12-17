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
const page = document.body.dataset.page;
const sidebar = $("#sidebar");
const menu = $("#menu");
function drawer(open) {
  sidebar.inert = !open;
  $("main").inert = open;
  sidebar.classList.toggle("open", open);
  $("#shade").hidden = !open;
  menu.setAttribute("aria-expanded", String(open));
  (open ? $("nav .active") : menu).focus({ preventScroll: true });
}
menu.onclick = () => drawer(true);
$("#shade").onclick = () => drawer(false);
sidebar.onclick = (event) => {
  if (event.target.closest("a")) drawer(false);
};
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!sidebar.inert) drawer(false);
  else $(".graphs .expanded")?.click();
});
$("#close").onclick = () => dialog.close();
dialog.onclose = () => ($("#toast").hidden = true);
const legacy = all("nav a").find(
  (a) => a.dataset.route === location.hash.slice(1),
);
if (page === "home" && legacy) location.replace(legacy.href);

const series = { cpu: [], gpu: [], net: [], ram: [], storage: [], battery: [] };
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
    const color = getComputedStyle($("#" + key))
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
}
if (page === "stats") {
  window.addEventListener("resize", redraw);
  for (const card of all(".graphs button"))
    card.onclick = () => {
      const expanded = card.classList.toggle("expanded");
      card.setAttribute("aria-pressed", String(expanded));
      document.body.classList.toggle("zoom", expanded);
      redraw();
    };
}
let previous,
  disconnected = false;
async function system() {
  const data = await api("system");
  const elapsed = previous ? data.sample_time - previous.sample_time : 0;
  const net =
    elapsed > 0
      ? Math.max(
          0,
          (data.network_bytes - previous.network_bytes) / elapsed / 1e6,
        )
      : null;
  previous = data;
  $("#net small").textContent = "Combined traffic";
  $("#battery small").textContent =
    data.battery == null
      ? "No battery detected"
      : data.charging
        ? "Plugged in"
        : "On battery";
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
if (volume)
  volume.oninput = () => {
    editing = true;
    paint(volume, volume.value);
  };
if (volume)
  volume.onchange = async () => {
    await sendMedia("set_volume", volume.value);
    editing = false;
  };
if (volume) volume.onpointercancel = () => (editing = false);
all("[data-media]").forEach(
  (b) => (b.onclick = () => sendMedia(b.dataset.media)),
);
function symbol(name) {
  const svg = $("#menu svg").cloneNode(true);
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
if (page === "screens") {
  $("#refresh").onclick = screens;
  screens();
}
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
    $("#title").textContent = "Confirm action";
    $("#confirm").hidden = false;
    dialog.showModal();
  };
let timer,
  pending = false;
const interval = ["stats", "audio"].includes(page) ? 2000 : 12000;
let delay = interval;
async function poll() {
  if (pending) return;
  clearTimeout(timer);
  if (document.hidden) return;
  pending = true;
  try {
    if (page === "stats") await system();
    else await api("connection");
    if (disconnected && page === "screens") screens();
    disconnected = false;
    if (page === "audio") await readAudio();
  } catch {
    disconnected = true;
    previous = null;
    for (const points of Object.values(series)) points.length = 0;
    for (const label of all(".graphs b, .graphs small, #details"))
      label.textContent = "—";
    redraw();
  } finally {
    $("#offline").hidden = !disconnected;
    const state = $("#state");
    if (state) {
      state.textContent = disconnected ? "Disconnected" : "Connected";
      state.style.setProperty("--c", disconnected ? "#ff7777" : "#45ecaa");
    }
    pending = false;
    delay = disconnected ? Math.min(delay * 1.5, 20000) : interval;
    timer = setTimeout(poll, delay);
  }
}
window.addEventListener("online", poll);
document.addEventListener("visibilitychange", poll);
window.addEventListener("pageshow", poll);
poll();
