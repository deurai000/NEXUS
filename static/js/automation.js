(() => {
  const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const picker = $("#routineSpace");
  let editing = null,
    workspaces = [],
    refreshId = 0,
    interval;
  function button(label, fn) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.onclick = fn;
    return b;
  }
  function card(parent, title, detail) {
    const item = document.createElement("div"),
      b = document.createElement("b"),
      sub = document.createElement("small"),
      actions = document.createElement("div");
    item.className = "job";
    b.textContent = title;
    sub.textContent = detail;
    actions.className = "row";
    item.append(b, sub, actions);
    parent.append(item);
    return actions;
  }
  function summary(s) {
    if (!s) return "Create a workspace first.";
    const parts = [s.apps.join(" + ")];
    if (s.volume != null && s.volume !== "")
      parts.push("Volume " + s.volume + "%");
    if (s.brightness != null && s.brightness !== "")
      parts.push("Brightness " + s.brightness + "%");
    if (+s.delay) parts.push(s.delay + "s delay");
    return parts.join(" · ");
  }
  function selected() {
    return workspaces[picker.selectedIndex];
  }
  picker.onchange = () => ($("#jobSummary").textContent = summary(selected()));
  function edit(job) {
    editing = job?.id ?? null;
    $("#jobTitle").textContent = job ? "Edit schedule" : "New schedule";
    workspaces = window.nexusSpaces.list();
    if (job) workspaces.unshift({ ...job.workspace, name: job.workspace.name });
    picker.replaceChildren();
    workspaces.forEach((s, i) =>
      picker.add(
        new Option(s.name + (job && i === 0 ? " · saved copy" : ""), String(i)),
      ),
    );
    picker.onchange();
    $("#jobTime").value = job?.clock || "09:00";
    for (const b of all("[data-day]"))
      b.setAttribute(
        "aria-pressed",
        String((job?.days ?? "01234").includes(b.dataset.day)),
      );
    if (job) $("#jobForm").scrollIntoView({ block: "start" });
  }
  for (const b of all("[data-day]"))
    b.onclick = () =>
      b.setAttribute(
        "aria-pressed",
        String(b.getAttribute("aria-pressed") !== "true"),
      );
  async function change(action, fields = {}) {
    try {
      await api("routines", { action, ...fields });
      if (action === "save" || action === "delete") edit();
      notify(
        {
          save: "Schedule saved",
          share: "Workspace shared",
          delete: "Schedule removed",
          pause: "Schedule paused",
          resume: "Schedule resumed",
          unshare: "Sharing stopped",
        }[action],
      );
      await refresh();
    } catch (e) {
      notify(e.message);
    }
  }
  $("#jobForm").onsubmit = async (e) => {
    e.preventDefault();
    const days = all("[data-day][aria-pressed=true]")
      .map((b) => b.dataset.day)
      .join("");
    if (!days || !selected())
      return notify("Select a workspace and at least one day.");
    $("#saveJob").disabled = true;
    await change("save", {
      ...(editing ? { id: editing } : {}),
      workspace: JSON.stringify(selected()),
      days,
      clock: $("#jobTime").value,
    });
    $("#saveJob").disabled = false;
  };
  $("#cancelJob").onclick = () => edit();
  $("#shareJob").onclick = () =>
    selected()
      ? change("share", { workspace: JSON.stringify(selected()) })
      : notify("Create a workspace first.");
  async function refresh() {
    const seq = ++refreshId;
    try {
      const data = await api("routines");
      if (seq !== refreshId) return;
      $("#pcTime").textContent = "PC local time · " + data.clock;
      $("#jobNotice").textContent = data.allowed
        ? "Scheduling enabled"
        : "Scheduling off. Enable scheduled workspaces before starting the server on the PC.";
      $("#jobNotice").classList.toggle("ready", data.allowed);
      $("#saveJob").disabled = !data.allowed;
      const jobs = $("#jobList"),
        library = $("#sharedList"),
        log = $("#runLog");
      jobs.textContent = data.jobs.length ? "" : "No schedules yet.";
      for (const j of data.jobs) {
        const row = card(
          jobs,
          j.clock + " · " + j.workspace.name,
          (j.enabled ? "" : "Paused · ") +
            [...j.days].map((n) => weekdays[n]).join(" ") +
            " · " +
            j.device_name +
            " · " +
            summary(j.workspace),
        );
        if (j.mine) {
          row.append(
            button("Edit", () => edit(j)),
            button(j.enabled ? "Pause" : "Resume", () =>
              change(j.enabled ? "pause" : "resume", { id: j.id }),
            ),
            button("Delete", () => {
              if (confirm("Delete this schedule?"))
                change("delete", { id: j.id });
            }),
          );
        }
      }
      library.textContent = data.library.length ? "" : "No shared workspaces.";
      for (const s of data.library) {
        const row = card(
          library,
          s.workspace.name,
          s.device_name + " · " + summary(s.workspace),
        );
        row.append(
          button("Import copy", () => {
            window.nexusSpaces.import(s.workspace);
            edit();
          }),
        );
        if (s.mine)
          row.append(button("Unshare", () => change("unshare", { id: s.id })));
      }
      log.textContent = data.history.length ? "" : "No recorded runs.";
      for (const entry of data.history)
        card(log, entry.title, entry.started + " · " + entry.result);
    } catch (e) {
      $("#jobNotice").textContent = e.message;
    }
  }
  $("#syncJobs").onclick = refresh;
  function origin(value) {
    const url = new URL(value);
    if (
      url.protocol !== "https:" ||
      url.username ||
      url.password ||
      url.pathname !== "/" ||
      url.search ||
      url.hash ||
      url.origin === location.origin
    )
      throw Error();
    return url.origin;
  }
  const key = "nexus.pcLinks";
  let pcs = [];
  try {
    const saved = JSON.parse(localStorage.getItem(key) || "[]");
    pcs = saved.filter(
      (p) => typeof p.name === "string" && origin(p.url) === p.url,
    );
  } catch {}
  function showPCs() {
    $("#activeName").textContent = $("#host").textContent;
    $("#activeUrl").textContent = location.origin;
    const list = $("#otherPCs");
    list.textContent = pcs.length ? "" : "No other PCs saved in this browser.";
    for (const pc of pcs) {
      const row = card(list, pc.name, pc.url);
      const a = document.createElement("a");
      a.href = origin(pc.url) + "/switch";
      a.textContent = "Open PC ↗";
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      row.append(
        a,
        button("Remove", () => savePCs(pcs.filter((p) => p !== pc))),
      );
    }
  }
  function savePCs(next) {
    try {
      localStorage.setItem(key, JSON.stringify(next));
      pcs = next;
      showPCs();
    } catch {
      notify("Could not save PC links.");
    }
  }
  $("#addPC").onsubmit = (e) => {
    e.preventDefault();
    try {
      const url = origin($("#pcAddress").value.trim()),
        name = $("#pcNickname").value.trim();
      if (!name) throw Error();
      savePCs([...pcs.filter((p) => p.url !== url), { name, url }]);
      e.target.reset();
    } catch {
      notify("Enter another PC’s HTTPS origin without a path or pairing code.");
    }
  };
  function enter(id) {
    clearInterval(interval);
    if (id === "automation") {
      edit();
      refresh();
      interval = setInterval(() => {
        if (!document.hidden) refresh();
      }, 30000);
    }
    if (id === "computers") showPCs();
  }
  document.addEventListener("navigate", (e) => enter(e.detail));
  enter(document.body.dataset.page);
})();
