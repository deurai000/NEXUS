(() => {
  const image = $("#liveFrame"),
    state = $("#liveState"),
    mode = $("#tapMode"),
    start = $("#connectView"),
    stop = $("#stopView");
  let token = "",
    url = "",
    generation = 0,
    timer,
    display = "",
    deadline = 0,
    control = false;
  const form = (fields) =>
    new URLSearchParams({
      ...fields,
      csrf_token: $("[name=csrf-token]").content,
    });
  function expand(value) {
    document.body.classList.toggle("viewing", value);
    $("#expandView").textContent = value ? "Exit" : "Expand";
  }
  function clear(message) {
    ++generation;
    clearTimeout(timer);
    token = "";
    mode.value = "";
    mode.disabled = true;
    control = false;
    image.hidden = true;
    image.removeAttribute("src");
    if (url) URL.revokeObjectURL(url);
    url = "";
    $("#placeholder").hidden = false;
    $("#liveType").hidden = true;
    $("#liveText").value = "";
    $("#saveFrame").disabled = $("#expandView").disabled = true;
    start.hidden = false;
    stop.hidden = true;
    start.disabled = false;
    state.textContent = message;
    $("#liveHint").textContent =
      "No audio. Screenshots save the displayed frame on this device.";
    expand(false);
  }
  function disconnect() {
    const key = token;
    clear("Disconnected");
    if (key)
      fetch("/api/screen/stop", {
        method: "POST",
        body: form({ key }),
        keepalive: true,
      }).catch(() => {});
  }
  async function frame(id) {
    if (id !== generation || !token) return;
    if (Date.now() >= deadline) {
      disconnect();
      return;
    }
    const begin = performance.now();
    try {
      const r = await fetch("/api/screen/frame", {
        method: "POST",
        body: form({ key: token, quality: $("#quality").value }),
        cache: "no-store",
        signal: AbortSignal.timeout(7000),
      });
      if (id !== generation) return;
      if (r.status !== 429) {
        if (!r.ok || !r.headers.get("content-type")?.startsWith("image/jpeg"))
          throw Error("Sharing ended or the display is unavailable.");
        const blob = await r.blob();
        if (id !== generation) return;
        const previous = url;
        url = URL.createObjectURL(blob);
        image.src = url;
        if (previous) URL.revokeObjectURL(previous);
        $("#placeholder").hidden = true;
        image.hidden = false;
        $("#saveFrame").disabled = $("#expandView").disabled = false;
        const remaining = Math.max(
          0,
          Math.ceil((deadline - Date.now()) / 1000),
        );
        state.textContent =
          "Live · " +
          display +
          " · " +
          Math.floor(remaining / 60) +
          ":" +
          String(remaining % 60).padStart(2, "0");
      }
      timer = setTimeout(
        () => frame(id),
        Math.max(
          0,
          1000 / Number($("#fps").value) - (performance.now() - begin),
        ),
      );
    } catch (e) {
      if (id === generation) {
        disconnect();
        state.textContent = e.message;
      }
    }
  }
  start.onclick = async () => {
    const id = ++generation;
    start.disabled = true;
    state.textContent = "Connecting…";
    try {
      const data = await api("screen/join", {});
      if (id !== generation) return;
      token = data.key;
      control = data.control;
      display = data.display;
      deadline = Date.now() + data.remaining * 1000;
      mode.disabled = !control;
      start.hidden = true;
      stop.hidden = false;
      $("#liveHint").textContent = control
        ? "Choose a pointer mode, then tap the image. Text goes to the focused PC window."
        : "View only. Enable mouse and keyboard on the PC before starting the server for interactive control.";
      frame(id);
    } catch (e) {
      if (id === generation) clear(e.message);
    }
  };
  mode.onchange = () => {
    $("#liveType").hidden = !control || !mode.value;
  };
  image.onclick = async (e) => {
    if (!mode.value || !control || !token) return;
    const b = image.getBoundingClientRect();
    try {
      await api("screen/pointer", {
        key: token,
        kind: mode.value,
        x: (e.clientX - b.left) / b.width,
        y: (e.clientY - b.top) / b.height,
      });
    } catch (e) {
      notify(e.message);
    }
  };
  async function key(action, text = "") {
    if (!token || !control || !mode.value) return;
    try {
      const r = await fetch("/api/tools/input", {
        method: "POST",
        headers: { "X-CSRF-Token": $("[name=csrf-token]").content },
        body: new URLSearchParams({ action, text }),
      });
      if (!r.ok) throw Error("Cannot send input. Check desktop permissions.");
      $("#liveText").value = "";
    } catch (e) {
      notify(e.message);
    }
  }
  $("#liveType").onsubmit = (e) => {
    e.preventDefault();
    key("text", $("#liveText").value);
  };
  $("#liveEnter").onclick = () => key("enter");
  stop.onclick = disconnect;
  $("#saveFrame").onclick = () => {
    if (!url) return;
    const a = document.createElement("a");
    a.href = url;
    a.download = "NEXUS-" + Date.now() + ".jpg";
    a.click();
  };
  $("#expandView").onclick = () =>
    expand(!document.body.classList.contains("viewing"));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") expand(false);
  });
  document.addEventListener("navigate", (e) => {
    if (e.detail !== "screen") disconnect();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) disconnect();
  });
  window.addEventListener("pagehide", disconnect);
})();
