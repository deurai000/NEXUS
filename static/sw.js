self.addEventListener("install", event => {
    event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", event => {
    event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", event => {
    const request = event.request;

    if (request.method !== "GET") {
        return;
    }

    if (request.mode !== "navigate") {
        return;
    }

    if (new URL(request.url).origin !== self.location.origin) {
        return;
    }

    event.respondWith(
        fetch(request).catch(() => {
            return new Response(
                `<!DOCTYPE html>
                <html lang="en">
                <head>
                    <meta name="viewport"
                          content="width=device-width, initial-scale=1">
                    <title>NEXUS Offline</title>

                    <style>
                        body {
                            background: #111827;
                            color: white;
                            font-family: Arial, sans-serif;
                            text-align: center;
                            padding: 50px 20px;
                        }

                        p {
                            color: #9ca3af;
                        }

                        a {
                            display: inline-block;
                            background: #2563eb;
                            color: white;
                            padding: 15px 30px;
                            border-radius: 12px;
                            text-decoration: none;
                        }
                    </style>
                </head>

                <body>
                    <h1>NEXUS</h1>
                    <h2>Computer Disconnected</h2>

                    <p>Make sure your computer is running
                    and connected to the network.</p>

                    <a href="/">Reconnect</a>
                    <script>
                        async function retry() {
                            try {
                                const r = await fetch('/api/health', {cache:'no-store'});
                                if (r.status === 401) {
                                    location.replace('/pair');
                                    return;
                                }
                                if (r.ok && (await r.json()).application === 'NEXUS') {
                                    location.reload();
                                    return;
                                }
                            } catch {}
                            setTimeout(retry, 4000);
                        }
                        retry();
                    </script>
                </body>
                </html>`,
                {
                    status: 503,
                    headers: {
                        "Content-Type": "text/html; charset=utf-8",
                        "Cache-Control": "no-store"
                    }
                }
            );
        })
    );
});
