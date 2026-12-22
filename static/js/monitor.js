function formatRate(bytes) {
  if (bytes < 1000) return Math.round(bytes) + " B/s";
  if (bytes < 1e6) return Number((bytes / 1000).toFixed(1)) + " kB/s";
  return Number((bytes / 1e6).toFixed(2)) + " MB/s";
}

function temperature(value) {
  return Number.isFinite(value) ? value + " °C" : "Temp unavailable";
}

function capacity(used, total) {
  if (!Number.isFinite(used) || !Number.isFinite(total)) return "Unavailable";
  return used.toFixed(1) + " / " + total.toFixed(1) + " GiB";
}

function batteryInfo(data) {
  if (!Number.isFinite(data.battery)) return "No battery reading";
  if (data.charging == null) return "Power source unavailable";
  if (data.charging) return "Plugged in";
  if (!Number.isFinite(data.battery_seconds)) return "On battery";
  const minutes = Math.max(1, Math.round(data.battery_seconds / 60));
  return "On battery · ~" + (minutes >= 60 ? Math.floor(minutes / 60) + " h " : "") +
    minutes % 60 + " min left";
}

function renderMonitor(data, series) {
  const down = data.download_bytes_per_second, up = data.upload_bytes_per_second;
  const net = Number.isFinite(down) && Number.isFinite(up) ? down + up : null;
  const temps = data.temperatures || {};
  const cpuInfo = [
    data.cpu_cores && data.cpu_cores + " cores",
    data.cpu_threads && data.cpu_threads + " threads",
  ].filter(Boolean).join(" · ");
  $("#details").textContent = "Last 60 samples · Tap a graph to expand";
  $("#cpu small").textContent = [cpuInfo, temperature(temps.cpu)].filter(Boolean).join(" · ");
  $("#gpu small").textContent =
    (data.gpu == null ? "Usage unavailable" : "Busiest engine") + " · " + temperature(temps.gpu);
  $("#ram small").textContent = capacity(data.ram_used, data.ram_total);
  $("#storage small").textContent = (data.drive || "") + " " +
    capacity(data.storage_used, data.storage_total) +
    (Number.isFinite(temps.drive) ? " · Hottest drive " + temperature(temps.drive) : "");
  $("#net small").textContent = net == null
    ? "Waiting for traffic samples" : "↓ " + formatRate(down) + " · ↑ " + formatRate(up);
  $("#battery small").textContent = batteryInfo(data);
  for (const key in series) {
    const points = series[key], value = key === "net" ? net : data[key];
    const label = $("#val-" + key), summary = $("#" + key + " .range");
    if (!Number.isFinite(value)) {
      points.length = 0;
      label.textContent = "—";
      summary.textContent = "Reading unavailable";
      continue;
    }
    points.push(value);
    if (points.length > 60) points.shift();
    const format = key === "net" ? formatRate : n => Number(n.toFixed(1)) + "%";
    label.textContent = format(value);
    const average = points.reduce((sum, n) => sum + n, 0) / points.length;
    summary.textContent = "Min " + format(Math.min(...points)) +
      " · Avg " + format(average) + " · Max " + format(Math.max(...points));
  }
}
