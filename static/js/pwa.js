if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js", {
        scope: "/"
    })
    .then(registration => {
        console.log("NEXUS PWA registered:", registration.scope);
    })
    .catch(error => {
        console.error("PWA registration failed:", error);
    });
}