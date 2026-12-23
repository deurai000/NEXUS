function setupPCControls() {
  const buttons = all("[data-power], [data-mode]");
  const projection = page === "screens";
  const permission = projection ? "projection" : "power";
  const feedback = $("#controlStatus");
  const approve = $("#approve");
  const warnings = {
    lock: "You will need to unlock Windows on your PC.",
    sleep: "The connection will drop until the PC wakes.",
    restart: "Save your work first. Restarting closes apps and disconnects this device.",
    shutdown: "Save your work first. Shutting down closes apps and turns off this PC.",
    internal: "Only the PC display will stay active.",
    duplicate: "Windows will show the same content on both displays.",
    extend: "Windows will extend the desktop across available displays.",
    external: "The PC display may turn off. Make sure another display is connected.",
  };
  let allowed = false, busy = false, generation = 0;
  function update() {
    for (const b of buttons) b.disabled = !allowed || busy || disconnected;
  }
  async function permissions() {
    const request = ++generation;
    allowed = false;
    update();
    try {
      const data = await api("tools/permissions");
      if (request !== generation) return;
      allowed = data[permission] === true;
      feedback.textContent = allowed
        ? "Connected to " + $("#host").textContent
        : "On Windows, stop the server, enable " +
          (projection ? "Display projection" : "PC power controls") + " and restart the server.";
    } catch {
      if (request === generation) feedback.textContent = "Cannot check permissions. Reload to retry.";
    }
    update();
  }
  function dismiss() {
    approve.onclick = null;
    if (dialog.open) dialog.close();
  }
  $("#cancelControl").onclick = dismiss;
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) dismiss();
  });
  window.addEventListener("pagehide", dismiss);
  window.addEventListener("nexus-disconnected", () => {
    generation++;
    allowed = false;
    dismiss();
    update();
    feedback.textContent = "Disconnected. Check the PC before trying again.";
  });
  window.addEventListener("nexus-reconnected", permissions);
  for (const b of buttons) {
    b.onclick = () => {
      if (!allowed || busy || disconnected || document.hidden) return;
      const key = b.dataset.mode || b.dataset.power;
      const label = b.textContent.trim();
      $("#title").textContent = projection ? "Change projection?" : label + "?";
      $("#warning").textContent = $("#host").textContent + " · " + warnings[key];
      $("#confirm").hidden = false;
      approve.textContent = label;
      approve.onclick = async () => {
        if (!dialog.open || busy || disconnected || !allowed || document.hidden) return;
        busy = true;
        const current = generation;
        update();
        dismiss();
        feedback.textContent = "Sending request…";
        try {
          await api(projection ? "displays/control" : "power",
            projection ? {mode: key, confirm: key} : {action: key, confirm: key});
          if (current !== generation) return;
          feedback.textContent = label + " requested.";
          if (projection) setTimeout(screens, 1800);
        } catch (e) {
          if (current === generation) feedback.textContent =
            e.name === "TimeoutError" || e instanceof TypeError
              ? "No response. Check the PC before trying again." : e.message;
        } finally {
          busy = false;
          update();
        }
      };
      dialog.showModal();
      $("#cancelControl").focus();
    };
  }
  permissions();
}
