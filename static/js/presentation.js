function setupPresentation(send) {
  const storageKey = "nexus.presentation.timer";
  const toggle = $("#timerToggle"), reset = $("#timerReset");
  const status = $("#showStatus"), controls = all("[data-slide]");
  let elapsed = 0, since = null, tick;
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey));
    if (Number.isSafeInteger(saved?.elapsed) && saved.elapsed >= 0 &&
        (saved.since === null || (Number.isSafeInteger(saved.since) &&
          saved.since > 0 && saved.since <= Date.now()))) {
      ({ elapsed, since } = saved);
    }
  } catch { /* Timer still works with storage disabled. */ }

  // Derive elapsed time from timestamps so throttled callbacks don't lose seconds.
  const total = () => elapsed + (since === null ? 0 : Math.max(0, Date.now() - since));
  function render() {
    clearTimeout(tick);
    const ms = total(), seconds = Math.floor(ms / 1000);
    const parts = [Math.floor(seconds / 60) % 60, seconds % 60];
    if (seconds >= 3600) parts.unshift(Math.floor(seconds / 3600));
    $("#elapsed").textContent = parts.map(n => String(n).padStart(2, "0")).join(":");
    const running = since !== null;
    $("#timerState").classList.toggle("running", running);
    $("#timerState").textContent = running ? "Running" : elapsed ? "Paused" : "Elapsed time";
    toggle.textContent = running ? "Pause timer" : elapsed ? "Resume timer" : "Start timer";
    reset.disabled = running || !elapsed;
    if (running && !document.hidden) tick = setTimeout(render, 1000 - ms % 1000);
  }
  function timer(value, running) {
    elapsed = value;
    since = running ? Date.now() : null;
    try {
      sessionStorage.setItem(storageKey, JSON.stringify({ elapsed, since }));
    } catch { /* Storage is optional. */ }
    render();
  }
  toggle.onclick = () => timer(total(), since === null);
  reset.onclick = () => timer(0, false);
  document.addEventListener("visibilitychange", render);
  window.addEventListener("pageshow", render);
  render();

  let allowed = false, busy = false, epoch = 0;
  function update() {
    for (const button of controls) button.disabled = !allowed || disconnected || busy;
  }
  async function checkAccess() {
    const check = ++epoch;
    allowed = false;
    update();
    try {
      const permissions = await send("permissions");
      if (check !== epoch) return;
      allowed = permissions.input === true;
      status.textContent = allowed
        ? "Focus your presentation on the PC. Start show also starts the timer."
        : "Enable Remote input on Windows before starting the server.";
    } catch {
      if (check === epoch) status.textContent = "Could not check remote input. Reload to retry.";
    }
    update();
  }
  window.addEventListener("nexus-disconnected", () => {
    epoch++;
    allowed = false;
    status.textContent = "Disconnected. The timer works offline.";
    update();
  });
  window.addEventListener("nexus-reconnected", checkAccess);
  for (const button of controls) {
    button.onclick = async () => {
      if (!allowed || disconnected || busy || document.hidden) return;
      const action = button.dataset.slide, request = epoch;
      busy = true;
      update();
      try {
        await send("input", new URLSearchParams({ action }));
        if (request !== epoch) return;
        if ((action === "present" || action === "present_current") && since === null)
          timer(0, true);
        if (action === "end_show" && since !== null) timer(total(), false);
        const key = button.querySelector("small")?.textContent;
        status.textContent = key ? "Sent " + key + " to the PC." : button.textContent.trim() + " slide sent.";
      } catch (error) {
        if (request === epoch) status.textContent = error.message || "Check your PC connection.";
      } finally {
        busy = false;
        update();
      }
    };
  }
  checkAccess();
}
