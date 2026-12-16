let serverOnline = null;

function updateConnectionStatus(online) {
    const status = document.getElementById("connection-status");

    if (!status) return;

    status.textContent = online
        ? "● Connected"
        : "● Disconnected";

    status.style.color = online
        ? "#22c55e"
        : "#ef4444";
}

async function checkConnection() {
    let isOnline = false;

    try {
        const response = await fetch("/api/health", {
            cache: "no-store",
            signal: AbortSignal.timeout(2000)
        });

        isOnline = response.ok;

    } catch (error) {
        isOnline = false;
    }

    updateConnectionStatus(isOnline);

    if (serverOnline === false && isOnline) {
        window.location.reload();
        return;
    }

    serverOnline = isOnline;

    setTimeout(checkConnection, 3000);
}

checkConnection();