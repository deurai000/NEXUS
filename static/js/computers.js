function pcOrigin(value) {
  const url = new URL(value);
  const label = "[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?";
  const names = new RegExp("^" + label + "[.](?:local|duckdns[.]org|" + label + "[.]ts[.]net)$");
  if (!names.test(url.hostname) || url.protocol !== "https:" || url.port !== "8443" ||
      url.username || url.password || url.pathname !== "/" || /[?#]/.test(value) ||
      url.origin === location.origin) throw Error("Invalid NEXUS address");
  return url.origin;
}

function setupComputers() {
  const key = "nexus.pcLinks";
  let pcs = [];
  try {
    for (const entry of JSON.parse(localStorage.getItem(key) || "[]")) {
      try {
        if (typeof entry.name === "string" && pcOrigin(entry.url) === entry.url)
          pcs.push(entry);
      } catch { /* Ignore broken legacy bookmarks. */ }
    }
  } catch { /* Session-only browsing is still available. */ }

  function save(next) {
    try {
      localStorage.setItem(key, JSON.stringify(next));
      pcs = next;
      renderSaved();
      return true;
    } catch {
      notify("Browser storage unavailable.");
      return false;
    }
  }

  function row(parent, pc, saved) {
    const card = document.createElement("div");
    card.className = "pc-row";
    const title = document.createElement("strong"), host = document.createElement("small");
    const link = document.createElement("a"), button = document.createElement("button");
    title.textContent = pc.name;
    host.textContent = pc.url;
    link.href = pcOrigin(pc.url) + "/switch";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "Open PC";
    button.textContent = saved ? "Remove" : "Save";
    button.onclick = () => {
      if (saved) save(pcs.filter(item => item.url !== pc.url));
      else if (save([...pcs.filter(item => item.url !== pc.url), pc])) notify("PC saved.");
    };
    card.append(title, host, link, button);
    parent.append(card);
  }

  function renderSaved() {
    const list = $("#savedPCs");
    list.textContent = pcs.length ? "" : "No saved PCs yet.";
    for (const pc of pcs) row(list, pc, true);
  }

  $("#addPC").onsubmit = event => {
    event.preventDefault();
    try {
      const name = $("#pcName").value.trim(), url = pcOrigin($("#pcUrl").value.trim());
      if (!name) throw Error();
      if (save([...pcs.filter(pc => pc.url !== url), { name, url }])) event.target.reset();
    } catch {
      notify("Enter another PC’s HTTPS address on port 8443 without a path or pairing code.");
    }
  };

  const status = $("#pcStatus"), check = $("#pcCheck");
  let generation = 0;
  function offline() {
    generation++;
    check.disabled = false;
    status.dataset.online = "false";
    status.textContent = "Unavailable · Check Wi-Fi or Tailscale and the server on Windows.";
    $("#nearbyPCs").replaceChildren();
  }
  async function refresh() {
    if (document.hidden || check.disabled) return;
    const request = ++generation, start = performance.now();
    check.disabled = true;
    try {
      const result = await api("computers");
      if (request !== generation) return;
      const ms = Math.round(performance.now() - start);
      const mode = {auto: "Automatic", lan: "Local discovery", tailscale: "Tailscale"}[result.mode];
      status.dataset.online = "true";
      status.textContent = "Connected · " + mode + " · " + ms + " ms round trip";
      const list = $("#nearbyPCs");
      list.replaceChildren();
      $("#pcHint").textContent = result.mode !== "lan"
        ? "Select Local discovery on both PCs in NEXUS Control → Settings."
        : result.nearby.length ? "Check each address on its PC before pairing."
        : "No other NEXUS PCs found. Check that both PCs share a trusted LAN.";
      for (const name of result.nearby)
        row(list, {name, url: pcOrigin("https://" + name + ":8443")}, false);
    } catch {
      if (request === generation) offline();
    } finally {
      if (request === generation) check.disabled = false;
    }
  }
  $("#pcOrigin").textContent = location.origin;
  check.onclick = refresh;
  window.addEventListener("nexus-disconnected", offline);
  window.addEventListener("nexus-reconnected", refresh);
  document.addEventListener("visibilitychange", refresh);
  renderSaved();
  refresh();
  setInterval(refresh, 15000);
}
if (typeof document !== "undefined") setupComputers();
