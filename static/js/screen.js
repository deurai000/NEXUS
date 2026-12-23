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
  const video = $("#liveVideo"), viewer = $("#screen .viewer");
  let peer, watchdog, expiry, level = 1, stable = 0;
  function settings() {
    const selected = $("#quality").value;
    const auto = selected === "auto";
    return {
      quality: auto ? ["data", "balanced", "detail"][level] : selected,
      fps: Math.min(Number($("#fps").value), auto ? [5, 10, 15][level] : 15),
    };
  }
  function adapt(slow) {
    if (slow) {
      level = Math.max(0, level - 1);
      stable = 0;
    } else if (++stable >= 5) {
      level = Math.min(2, level + 1);
      stable = 0;
    }
  }
  function fit() {
    const target = video.hidden ? image : video;
    const aspect = video.hidden ? image.naturalWidth / image.naturalHeight
                                : video.videoWidth / video.videoHeight;
    if (aspect) target.style.width =
      Math.min(viewer.clientWidth, viewer.clientHeight * aspect) * Number($("#zoom").value) + "px";
  }
  new ResizeObserver(fit).observe(viewer);
  image.onload = video.onresize = $("#zoom").onchange = fit;
  function status(label) {
    const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    state.textContent = label + " · " + display + " · " + Math.floor(left / 60)
      + ":" + String(left % 60).padStart(2, "0");
  }
  function closeVideo() {
    clearTimeout(watchdog);
    peer?.close();
    peer = null;
    video.hidden = true;
    video.srcObject = null;
  }
  async function stream(id) {
    if (!window.RTCPeerConnection) return frame(id);
    let pc = peer, last, stalled = 0, switching = false;
    const current = () => id === generation && !switching && pc === peer;
    async function fallback() {
      if (!current()) return;
      switching = true;
      closeVideo();
      state.textContent = "Switching to images…";
      try {
        await api("screen/fallback", {key: token});
        frame(id);
      } catch (error) {
        if (id === generation) clear(error.message);
      }
    }
    async function tune() {
      if (!current()) return;
      try {
        const stats = await pc.getStats();
        if (!current()) return;
        stats.forEach((report) => {
          if (report.type !== "inbound-rtp") return;
          if (last) {
            stalled = report.framesDecoded === last.framesDecoded ? stalled + 1 : 0;
            adapt(report.packetsLost > last.packetsLost + 1 ||
              report.framesDropped > last.framesDropped + 1 || stalled > 0);
          }
          last = report;
        });
        if (stalled >= 2) return fallback();
        await api("screen/tune", {key: token, ...settings()});
        if (!current()) return;
        status("Live");
        watchdog = setTimeout(tune, 2000);
      } catch {
        fallback();
      }
    }
    try {
      pc = peer = new RTCPeerConnection({iceServers: []});
      pc.addTransceiver("video", {direction: "recvonly"});
      pc.ontrack = ({track}) => {
        if (!current()) return;
        video.onplaying = () => {
          if (!current() || !video.hidden) return;
          clearTimeout(watchdog);
          $("#placeholder").hidden = true;
          video.hidden = false;
          $("#saveFrame").disabled = $("#expandView").disabled = false;
          fit();
          tune();
        };
        video.srcObject = new MediaStream([track]);
        video.play().catch(fallback);
      };
      pc.onconnectionstatechange = () => {
        if (pc.connectionState === "failed") fallback();
      };
      watchdog = setTimeout(fallback, 8500);
      await pc.setLocalDescription(await pc.createOffer());
      if (pc.iceGatheringState !== "complete") {
        await new Promise((resolve) => {
          setTimeout(resolve, 1400);
          pc.onicegatheringstatechange = () => {
            if (pc.iceGatheringState === "complete") resolve();
          };
        });
      }
      if (!current()) return;
      const answer = await api("screen/offer", {key: token, sdp: pc.localDescription.sdp});
      if (current()) await pc.setRemoteDescription(answer);
    } catch {
      fallback();
    }
  }
  const form = (fields) =>
    new URLSearchParams({
      ...fields,
      csrf_token: $("[name=csrf-token]").content,
    });
  function expand(value) {
    document.body.classList.toggle("viewing", value);
    if (value) {
      document.documentElement.requestFullscreen?.()
        .then(() => window.screen.orientation?.lock?.("landscape"))
        .catch(() => {});
    } else if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    }
    $("#expandView").textContent = value ? "Exit" : "Expand";
  }
  function clear(message) {
    ++generation;
    clearTimeout(timer);
    clearTimeout(expiry);
    closeVideo();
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
        body: form({ key: token, quality: settings().quality }),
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
        status("Images");
        adapt(performance.now() - begin > 230);
        fit();
      }
      timer = setTimeout(
        () => frame(id),
        Math.max(
          0,
          1000 / Math.min(10, settings().fps) - (performance.now() - begin),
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
      expiry = setTimeout(disconnect, data.remaining * 1000);
      level = 1;
      stable = 0;
      stream(id);
    } catch (e) {
      if (id === generation) clear(e.message);
    }
  };
  mode.onchange = () => {
    $("#liveType").hidden = !control || !mode.value;
  };
  video.onclick = image.onclick = async (e) => {
    if (!mode.value || !control || !token) return;
    const b = e.currentTarget.getBoundingClientRect();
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
      await api("screen/keyboard", {key: token, kind: action, text});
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
    let src = url;
    if (!video.hidden) {
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext("2d").drawImage(video, 0, 0);
      src = canvas.toDataURL("image/jpeg");
    }
    if (!src) return;
    const a = document.createElement("a");
    a.href = src;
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
  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement) expand(false);
  });
  window.addEventListener("nexus-disconnected", disconnect);
  window.addEventListener("pagehide", disconnect);
})();
