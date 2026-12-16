
function updateMetric(id, value) {
    const text = document.getElementById(id);
    const bar = document.getElementById(id + "-bar");

    if (value === null) {
        text.textContent = "N/A";
        bar.style.width = "0%";
        return;
    }

    text.textContent = value.toFixed(1) + "%";
    bar.style.width = value + "%";

    if (id === "battery") {
        bar.style.background =
            value <= 20 ? "#ef4444" : "#34d399";
    } else if (value >= 85) {
        bar.style.background = "#ef4444";
    } else if (value >= 65) {
        bar.style.background = "#f59e0b";
    } else {
        bar.style.background = "#60a5fa";
    }
}


async function updateSystem() {
    const status = document.getElementById(
        "connection-status"
    );

    try {
        const response = await fetch("/api/system", {
            cache: "no-store",
            signal: AbortSignal.timeout(5000)
        });

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (!response.ok) {
            throw new Error("Connection failed");
        }

        const data = await response.json();

        updateMetric("cpu", data.cpu);
        updateMetric("ram", data.ram);
        updateMetric("storage", data.storage);
        updateMetric("battery", data.battery);

        document.getElementById("cpu-details").textContent =
            data.cpu_cores + " Cores / " +
            data.cpu_threads + " Threads";

        document.getElementById("ram-details").textContent =
            data.ram_used + " / " +
            data.ram_total + " GB";

        document.getElementById("storage-details").textContent =
            data.storage_used + " / " +
            data.storage_total + " GB";

        document.getElementById("battery-details").textContent =
            data.battery === null
                ? "Battery unavailable"
                : data.charging
                    ? "Plugged in"
                    : "On battery";

        status.textContent = "● Connected";
        status.style.color = "#34d399";

    } catch (error) {
        status.textContent = "● Disconnected";
        status.style.color = "#ef4444";
    } finally {
        setTimeout(updateSystem, 2000);
    }
}

updateSystem();

let notificationTimer;

function showNotification(message, success) {

    const notification = document.getElementById(
        "notification"
    );

    notification.textContent = message;

    notification.className = success
        ? "notification success"
        : "notification failure";

    clearTimeout(notificationTimer);

    notificationTimer = setTimeout(() => {
        notification.className = "";
        notification.textContent = "";
    }, 3000);
}


async function launchApp(appId) {

    const csrfToken = document.querySelector(
        'meta[name="csrf-token"]'
    ).content;

    try {

        const response = await fetch("/api/launch", {
            method: "POST",

            body: new URLSearchParams({
                app_id: appId,
                csrf_token: csrfToken
            }),

            signal: AbortSignal.timeout(5000)
        });

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (response.status === 403) {
            showNotification(
                "Session expired. Refresh the page.",
                false
            );
            return;
        }

        const result = await response.json();

        showNotification(
            result.message,
            result.success
        );

    } catch (error) {

        showNotification(
            "Unable to connect to NEXUS",
            false
        );
    }
}

const volumeSlider = document.getElementById(
    "volume-slider"
);

let mediaBusy = false;
let mediaPolling = false;


function updateAudioDisplay(data) {

    document.getElementById(
        "volume-value"
    ).textContent = data.volume + "%";

    volumeSlider.value = data.volume;
    volumeSlider.disabled = false;

    const muteButton = document.getElementById(
        "mute-button"
    );

    muteButton.textContent = data.muted
        ? "Unmute"
        : "Mute";

    muteButton.classList.toggle(
        "muted", data.muted
    );

    document.getElementById(
        "media-status"
    ).textContent = data.muted
        ? "Audio muted"
        : "Audio connected";
}


async function updateAudio() {

    if (mediaBusy || mediaPolling) {
        return;
    }

    mediaPolling = true;

    try {

        const response = await fetch("/api/media", {
            cache: "no-store",
            signal: AbortSignal.timeout(5000)
        });

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (!response.ok) {
            throw new Error("Audio unavailable");
        }

        const data = await response.json();

        if (!mediaBusy) {
            updateAudioDisplay(data);
        }

    } catch (error) {

        document.getElementById(
            "media-status"
        ).textContent = "Audio unavailable";

    } finally {
        mediaPolling = false;
    }
}


async function sendMedia(action, value = "") {

    if (mediaBusy) {
        return;
    }

    mediaBusy = true;

    const csrfToken = document.querySelector(
        'meta[name="csrf-token"]'
    ).content;

    try {

        const response = await fetch(
            "/api/media/control",
            {
                method: "POST",

                body: new URLSearchParams({
                    action: action,
                    value: value,
                    csrf_token: csrfToken
                }),

                signal: AbortSignal.timeout(5000)
            }
        );

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (response.status === 403) {
            showNotification(
                "Refresh the page and try again.",
                false
            );
            return;
        }

        const result = await response.json();

        if (result.success) {
            updateAudioDisplay(result);
        } else {
            showNotification(
                result.message,
                false
            );
        }

    } catch (error) {

        showNotification(
            "Media control failed",
            false
        );

    } finally {
        mediaBusy = false;
    }
}


if (volumeSlider) {

    volumeSlider.addEventListener("input", () => {

        document.getElementById(
            "volume-value"
        ).textContent = volumeSlider.value + "%";

    });

    volumeSlider.addEventListener("change", () => {

        sendMedia(
            "set_volume",
            volumeSlider.value
        );

    });

    updateAudio();

    setInterval(updateAudio, 2000);
}

let displayBusy = false;


async function updateDisplays() {

    const list = document.getElementById(
        "display-list"
    );

    const count = document.getElementById(
        "display-count"
    );

    if (!list || !count) {
        return;
    }

    try {

        const response = await fetch(
            "/api/displays",
            {
                cache: "no-store",
                signal: AbortSignal.timeout(5000)
            }
        );

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (!response.ok) {
            throw new Error("Detection failed");
        }

        const data = await response.json();

        count.textContent =
            data.count + " active display(s)";

        list.replaceChildren();

        data.displays.forEach(display => {

            const card = document.createElement("div");

            card.className = display.primary
                ? "display-card primary"
                : "display-card";

            const screen = document.createElement("div");

            screen.className = "display-screen";
            screen.textContent = display.id;

            const name = document.createElement("h3");

            name.textContent = display.primary
                ? "Primary Display"
                : "Secondary Display";

            const resolution = document.createElement("p");

            resolution.textContent =
                display.width + " × " + display.height;

            const position = document.createElement("p");

            position.textContent =
                "Position: " + display.x + ", " + display.y;

            card.append(
                screen,
                name,
                resolution,
                position
            );

            list.appendChild(card);
        });

    } catch (error) {

        count.textContent =
            "Display detection unavailable";
    }
}


async function setDisplayMode(mode) {

    if (displayBusy) {
        return;
    }

    if (mode === "internal" || mode === "external") {

        if (!confirm(
            "Switch to a single display?"
        )) {
            return;
        }
    }

    displayBusy = true;

    try {

        const csrfToken = document.querySelector(
            'meta[name="csrf-token"]'
        ).content;

        const response = await fetch(
            "/api/displays/control",
            {
                method: "POST",

                body: new URLSearchParams({
                    mode: mode,
                    csrf_token: csrfToken
                }),

                signal: AbortSignal.timeout(5000)
            }
        );

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (response.status === 403) {
            showNotification(
                "Refresh the page and try again.",
                false
            );
            return;
        }

        const result = await response.json();

        showNotification(
            result.message,
            result.success
        );

        if (result.success) {
            setTimeout(updateDisplays, 1500);
            setTimeout(updateDisplays, 4000);
        }

    } catch (error) {

        showNotification(
            "Display control failed",
            false
        );

    } finally {
        displayBusy = false;
    }
}


updateDisplays();

setInterval(updateDisplays, 10000);

let brightnessBusy = false;
let windowBusy = false;


async function updateBrightness() {

    const list = document.getElementById(
        "brightness-list"
    );

    if (!list || brightnessBusy) {
        return;
    }

    brightnessBusy = true;

    try {

        const response = await fetch(
            "/api/brightness",
            {
                cache: "no-store",
                signal: AbortSignal.timeout(15000)
            }
        );

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (!response.ok) {
            throw new Error("Brightness unavailable");
        }

        const data = await response.json();

        list.replaceChildren();

        if (data.monitors.length === 0) {

            list.textContent =
                "No supported brightness controls found.";

            return;
        }

        data.monitors.forEach(monitor => {

            const card = document.createElement("div");
            card.className = "brightness-card";

            const title = document.createElement("h3");

            title.textContent =
                monitor.name || "Monitor";

            card.appendChild(title);

            if (monitor.brightness === null) {

                const message = document.createElement("p");

                message.textContent =
                    "Brightness control unavailable";

                card.appendChild(message);
                list.appendChild(card);

                return;
            }

            const value = document.createElement("div");

            value.className = "brightness-value";

            value.textContent =
                monitor.brightness + "%";

            const slider = document.createElement("input");

            slider.type = "range";
            slider.min = "10";
            slider.max = "100";
            slider.value = monitor.brightness;

            slider.setAttribute(
                "aria-label",
                "Brightness for " + monitor.name
            );

            slider.addEventListener("input", () => {

                value.textContent =
                    slider.value + "%";

            });

            slider.addEventListener("change", async () => {

                slider.disabled = true;

                const result = await sendBrightness(
                    monitor.id,
                    slider.value
                );

                slider.disabled = false;

                if (result && result.success) {

                    slider.value = result.brightness;

                    value.textContent =
                        result.brightness + "%";

                } else {

                    updateBrightness();

                }

            });

            card.append(value, slider);

            list.appendChild(card);

        });

    } catch (error) {

        list.textContent =
            "Brightness detection unavailable";

    } finally {

        brightnessBusy = false;

    }
}


async function sendBrightness(monitorId, value) {

    if (brightnessBusy) {
        return null;
    }

    brightnessBusy = true;

    try {

        const csrfToken = document.querySelector(
            'meta[name="csrf-token"]'
        ).content;

        const response = await fetch(
            "/api/brightness/control",
            {
                method: "POST",

                body: new URLSearchParams({
                    monitor_id: monitorId,
                    value: value,
                    csrf_token: csrfToken
                }),

                signal: AbortSignal.timeout(15000)
            }
        );

        if (response.status === 401) {
            window.location.href = "/pair";
            return null;
        }

        if (response.status === 403) {

            showNotification(
                "Refresh the page and try again.",
                false
            );

            return null;
        }

        const result = await response.json();

        showNotification(
            result.message,
            result.success
        );

        return result;

    } catch (error) {

        showNotification(
            "Brightness control failed",
            false
        );

        return null;

    } finally {

        brightnessBusy = false;

    }
}


async function sendWindow(action) {

    if (windowBusy) {
        return;
    }

    windowBusy = true;

    try {

        const csrfToken = document.querySelector(
            'meta[name="csrf-token"]'
        ).content;

        const response = await fetch(
            "/api/windows/control",
            {
                method: "POST",

                body: new URLSearchParams({
                    action: action,
                    csrf_token: csrfToken
                }),

                signal: AbortSignal.timeout(5000)
            }
        );

        if (response.status === 401) {
            window.location.href = "/pair";
            return;
        }

        if (response.status === 403) {

            showNotification(
                "Refresh the page and try again.",
                false
            );

            return;
        }

        const result = await response.json();

        showNotification(
            result.message,
            result.success
        );

    } catch (error) {

        showNotification(
            "Window control failed",
            false
        );

    } finally {

        windowBusy = false;

    }
}


updateBrightness();
