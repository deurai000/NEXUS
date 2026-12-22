function setupMedia() {
  const volume = $("#volume");
  const mixerButtons = ["volume_down", "volume_up", "mute"];
  let editing = false, version = 0, refresh, writing = false;

  let pendingVolume = null;
  function button(action, icon, label) {
    const control = $("[data-media=" + action + "]");
    control.querySelector("use").setAttribute("href", "/static/dashboard.svg#" + icon);
    control.title = label;
    control.setAttribute("aria-label", label);
  }
  function playback(info) {
    const labels = {
      playing: "Playing", paused: "Paused", stopped: "Stopped",
      changing: "Changing track", opened: "Ready", closed: "Closed",
      idle: "No active player", unavailable: "Playback status unavailable",
    };
    const state = info?.state ?? "unavailable";
    const playing = state === "playing";
    $("#playbackState").textContent = labels[state] || labels.unavailable;
    $("#playbackState").dataset.state = state;
    $("#trackTitle").textContent = info?.title || "Windows media";
    const artist = $("#trackArtist");
    artist.hidden = !info?.artist;
    artist.textContent = info?.artist || "";
    button("play_pause", playing ? "pause" : "play",
      playing ? "Pause" : ["paused", "stopped"].includes(state) ? "Play" : "Play or pause");
  }
  function mixer(data) {
    const available = Number.isFinite(data.volume);
    volume.disabled = !available;
    for (const action of mixerButtons)
      $("[data-media=" + action + "]").disabled = !available;
    if (available) paint(volume, data.volume);
    else {
      paint(volume, 0);
      volume.nextElementSibling.textContent = "—";
    }
    $("#sound").textContent = !available ? "Audio output unavailable" :
      data.muted ? "Muted" : "Windows audio output";
    button("mute", data.muted ? "volume-x" : "volume-2", data.muted ? "Unmute" : "Mute");
  }
  async function read() {
    if (writing || document.hidden) return;
    const request = ++version;
    try {
      const data = await api("media");
      if (request !== version) return;
      playback(data.playback);
      if (!editing) mixer(data);
    } catch {
      if (request !== version) return;
      playback(null);
      if (!editing) mixer({});
    }
  }
  async function command(action, value = "") {
    if (disconnected) return;
    if (writing) {
      if (action === "set_volume") pendingVolume = value;
      return;
    }
    writing = true;
    const request = ++version;
    clearTimeout(refresh);
    try {
      const data = await api("media/control", { action, value });
      if (request === version && !editing && pendingVolume === null && Number.isFinite(data.volume)) mixer(data);
    } catch (e) {
      notify(e.message);
    } finally {
      writing = false;
      const latest = pendingVolume;
      pendingVolume = null;
      if (latest !== null && !document.hidden) command("set_volume", latest);
      else refresh = setTimeout(read, 350);
    }
  }
  window.addEventListener("nexus-disconnected", () => {
    ++version;
    pendingVolume = null;
    clearTimeout(refresh);
    editing = false;
    playback(null);
    mixer({});
  });
  volume.oninput = () => {
    editing = true;
    paint(volume, volume.value);
  };
  volume.onchange = () => {
    editing = false;
    command("set_volume", volume.value);
  };
  volume.onpointercancel = () => {
    editing = false;
    read();
  };
  all("[data-media]").forEach(b => b.onclick = () => command(b.dataset.media));
  return read;
}
