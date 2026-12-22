function fileSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 ** 2) return (bytes / 1024).toFixed(1) + " KiB";
  return (bytes / 1024 ** 2).toFixed(1) + " MiB";
}

function setupUploads(transfer, log) {
  const form = $("#upload"), picker = form.querySelector("input");
  const submit = form.querySelector("button.primary"), stop = $("#stopBatch");
  const list = $("#uploadList"), message = $("#transferStatus"), progress = $("#progress");
  let pending = [], busy = false, stopping = false;
  function render() {
    list.replaceChildren();
    for (const file of pending) {
      const row = document.createElement("li");
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", "Remove " + file.name + " from queue");
      remove.disabled = busy;
      remove.onclick = () => {
        pending = pending.filter(item => item !== file);
        render();
      };
      row.append(file.name + " · " + fileSize(file.size), remove);
      list.append(row);
    }
    picker.disabled = busy;
    submit.disabled = busy || !pending.length;
    submit.textContent = pending.length
      ? "Send " + pending.length + " to Inbox · " + fileSize(pending.reduce((n, f) => n + f.size, 0))
      : "Send to Inbox";
  }
  function select(files) {
    if (busy) return;
    pending = Array.from(files);
    picker.value = "";
    message.textContent = "";
    render();
  }
  picker.onchange = () => select(picker.files);
  const drop = $("#dropzone");
  drop.ondragover = e => {
    e.preventDefault();
    if (!busy) drop.classList.add("over");
  };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => {
    e.preventDefault();
    drop.ondragleave();
    select(e.dataTransfer.files);
  };
  stop.onclick = () => {
    stopping = true;
    stop.disabled = true;
    stop.textContent = "Finishing current file…";
  };
  async function queue(files, up) {
    if (busy) return notify("A transfer is in progress.");
    if (!files.length) return;
    busy = true;
    stopping = false;
    stop.hidden = !up || files.length < 2;
    stop.disabled = false;
    stop.textContent = "Stop after this file";
    progress.hidden = false;
    render();
    let ok = 0, processed = 0, error = "";
    const remaining = [];
    try {
      for (const file of files) {
        if (stopping) break;
        processed++;
        if (processed === files.length) stop.hidden = true;
        try {
          if (file.size > 50 * 1024 ** 2 || (!file.size && up))
            throw Error("Choose a nonempty file up to 50 MiB.");
          await transfer(file, up, processed, files.length);
          log(file.name, up ? "Sent" : "Received");
          ok++;
        } catch (e) {
          remaining.push(file);
          error ||= e.message;
          log(file.name, e.message);
        }
      }
      if (up) pending = remaining.concat(files.slice(processed));
      message.textContent = ok + " of " + files.length + " transferred. " +
        (processed < files.length ? "Batch stopped. " : "") + error;
    } finally {
      busy = false;
      progress.hidden = stop.hidden = true;
      render();
    }
  }
  form.onsubmit = e => {
    e.preventDefault();
    return queue(pending, true);
  };
  render();
  return file => queue([file], false);
}

function setupClipboard(send) {
  const clip = $("#clip"), count = $("#clipCount"), read = $("#readClip");
  const write = $("#pushClip"), copy = $("#copyClip");
  let generation = 0, busy = false;
  function update() {
    count.textContent = clip.value.length + " / 2048";
    read.disabled = busy;
    write.disabled = busy || !clip.value;
    copy.disabled = !clip.value;
  }
  function clear() {
    generation++;
    clip.value = "";
    update();
  }
  async function exchange(action) {
    if (busy || document.hidden) return;
    const request = ++generation;
    busy = true;
    update();
    try {
      const result = await send("clipboard", new URLSearchParams({
        action, text: action === "write" ? clip.value : "",
      }));
      if (request !== generation || document.hidden) return;
      if (action === "read") clip.value = result.text;
      else notify("PC clipboard updated");
    } catch (e) {
      if (request === generation) notify(e.message);
    } finally {
      busy = false;
      update();
    }
  }
  read.onclick = () => exchange("read");
  write.onclick = () => exchange("write");
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(clip.value);
      notify("Copied here");
    } catch {
      notify("Select the text and copy it manually.");
    }
  };
  clip.oninput = () => { generation++; update(); };
  $("#clearClip").onclick = clear;
  document.addEventListener("visibilitychange", () => { if (document.hidden) clear(); });
  window.addEventListener("pagehide", clear);
  window.addEventListener("nexus-disconnected", clear);
  clear();
}
