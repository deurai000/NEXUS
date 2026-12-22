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
function chart(canvas, key) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight;
  if (!w || !h) return;
  const scale = Math.min(devicePixelRatio, 2);
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const points = series[key];
  if (!points.length) return;
  const color = getComputedStyle($("#" + key))
    .getPropertyValue("--c")
    .trim();
  const peak = key === "net" ? Math.max(0.01, ...points) * 1.12 : 100;
  const step = (w - 16) / Math.max(1, points.length - 1);
  const ys = points.map(
    (v) => h - 9 - (h - 18) * Math.min(1, Math.max(0, v / peak)),
  );
  // Monotone cubic interpolation passes through the actual samples without
  // overshooting at peaks or adding movement to a steady signal.
  const slopes = ys.map((y, i) => {
    if (!i) return ys[1] - y;
    if (i === ys.length - 1) return y - ys[i - 1];
    const a = y - ys[i - 1],
      b = ys[i + 1] - y;
    return a * b > 0 ? (2 * a * b) / (a + b) : 0;
  });
  const line = new Path2D();
  line.moveTo(8, ys[0]);
  if (ys.length === 1) line.lineTo(w - 8, ys[0]);
  for (let i = 1; i < ys.length; i++) {
    const x = 8 + i * step;
    line.bezierCurveTo(
      x - (2 * step) / 3,
      ys[i - 1] + slopes[i - 1] / 3,
      x - step / 3,
      ys[i] - slopes[i] / 3,
      x,
      ys[i],
    );
  }
  const area = new Path2D(line);
  area.lineTo(w - 8, h);
  area.lineTo(8, h);
  area.closePath();
  const glow = ctx.createLinearGradient(0, Math.min(...ys), 0, h);
  glow.addColorStop(0, color + "63");
  glow.addColorStop(1, color + "04");
  ctx.fillStyle = glow;
  ctx.fill(area);
  ctx.strokeStyle = color;
  ctx.lineWidth = 2.5;
  ctx.lineCap = "round";
  ctx.shadowColor = color + "88";
  ctx.shadowBlur = 6;
  ctx.stroke(line);
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(w - 8, ys.at(-1), 3.5, 0, Math.PI * 2);
  ctx.fill();
}
function redraw() {
  if (page !== "stats") return;
  const expanded = $(".graphs .expanded");
  for (const key in series)
    if (!expanded || expanded.id === key) chart($("#" + key + " canvas"), key);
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
  if (elapsed > 5 || elapsed < 0)
    for (const data of Object.values(series)) data.length = 0;
  const net =
    elapsed > 0 && elapsed <= 5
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
  pending = false,
  pollAgain = false,
  failures = 0;
const interval = page === "stats" ? 1000 : page === "audio" ? 2000 : 12000;
function setConnection(online) {
  if (!online && !disconnected)
    window.dispatchEvent(new Event("nexus-disconnected"));
  const restored = online && disconnected;
  disconnected = !online;
  $("#offline").hidden = online;
  const state = $("#state");
  if (state) {
    state.textContent = online ? "Connected" : "Reconnecting…";
    state.style.setProperty("--c", online ? "#45ecaa" : "#ffae65");
  }
  if (!online) {
    previous = null;
    for (const points of Object.values(series)) points.length = 0;
    for (const label of all(".graphs b, .graphs small, #details"))
      label.textContent = "—";
    redraw();
  } else if (restored) {
    if (page === "screens") screens();
    window.dispatchEvent(new Event("nexus-reconnected"));
  }
}
async function poll() {
  clearTimeout(timer);
  if (document.hidden) return;
  if (pending) {
    pollAgain = true;
    return;
  }
  pending = true;
  try {
    if (page === "stats") await system();
    else await api("connection");
    if (navigator.onLine === false) throw Error("Offline");
    failures = 0;
    setConnection(true);
    if (page === "audio") await readAudio();
  } catch {
    failures++;
    setConnection(false);
  } finally {
    pending = false;
    const delay = disconnected
      ? Math.min(1000 * 2 ** Math.min(failures, 4), 15000)
      : interval;
    if (!document.hidden) timer = setTimeout(poll, pollAgain ? 0 : delay);
    pollAgain = false;
  }
}
window.addEventListener("offline", () => setConnection(false));
window.addEventListener("online", poll);
document.addEventListener("visibilitychange", poll);
window.addEventListener("pageshow", poll);
poll();
