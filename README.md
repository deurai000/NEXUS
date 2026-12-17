# NEXUS

Use your phone or tablet to control a nearby Windows PC over the same trusted network. Open NEXUS on Windows and pair from your mobile browser.

[Windows installers and release notes](https://github.com/deurai000/NEXUS/releases)

## Set up v4.2.0

1. Run `NEXUS-Setup-4.2.0.exe` on Windows x64. The installer is unsigned, includes Python and leaves existing installations untouched.
2. Open **NEXUS** from Start. Select **Configure DuckDNS HTTPS** and enter your own [DuckDNS](https://www.duckdns.org/) hostname and token. The server starts after setup and whenever you open the configured controller.
3. Wait for **Server Online**. Click **Pair New Device**, scan the QR code within two minutes, name your device and approve the matching request on Windows.
4. Optionally enable **Start NEXUS and its server at Windows sign-in**. Closing the window keeps NEXUS in the tray. Choose **Quit NEXUS** to exit.

Keep tokens and QR codes private. DuckDNS publishes the PC's local IP address in DNS. Leave router port forwarding off.

## Using NEXUS

Home shows the time and date. Tap **Set weather location** to choose a city for [Open-Meteo](https://open-meteo.com/) weather. The bottom-left corner shows connection status and a shortcut to PC controls. Tap **☰** to open a page.

| Page | Controls |
| --- | --- |
| Applications | Search detected Windows apps, tap to launch or use **Edit favorites** to save up to eight. **Refresh** rescans Windows. |
| System Monitor | Tap any live graph to expand or restore it. CPU, GPU, RAM, storage, network and battery curves use actual samples. |
| Remote | Touchpad, keyboard and presentation controls. |
| Media | Playback, volume and audio output. |
| Files | Upload to Inbox, download from Outbox or share clipboard text. |
| Displays | Projection mode and brightness on supported monitors. |
| Windows | Move, snap or minimize the active window. |
| Workspaces | Save and launch groups of up to six apps. |
| PC Controls | Lock, sleep, restart or shut down the PC. |
| Settings | Change the weather city, review permissions or manage paired devices. |

**Uninstall an app** — In Applications, tap **Uninstall…**, select an app and request removal. Review the app and device in NEXUS Control within 90 seconds. Remote input pauses during approval. Decline unexpected requests. Removal can erase app data or affect other apps in the same package. Follow any additional Windows prompts. For an unmatched desktop installer, finish in **Settings → Installed apps**. Refresh the list afterward.

## Troubleshooting

- **Can't connect after switching Wi-Fi?** Connect both devices to the same trusted network. NEXUS retries when the PC address changes. Allow time for DuckDNS to update. Check the hostname and network if a certificate warning appears. Never bypass it.
- **Port 5000 occupied or old version showing?** Choose **Quit NEXUS** in the tray, then open one copy and check its version.
- **Remote or Files unavailable?** Stop the server, enable the required permissions on Windows and click **Start Server**. Permissions apply to all paired devices and reset when you quit.
- **Missing app?** NEXUS reads Windows desktop and Store registrations. Portable programs and shortcuts requiring custom arguments may be missing. Some system apps cannot be removed.

## Run from source (optional)

Use Windows x64 and Python 3.13. Place a Windows amd64 Caddy build with the [DuckDNS module](https://github.com/caddy-dns/duckdns) at `data/caddy-duckdns.exe`. Run these commands in PowerShell from the project root.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path config.py)) { Copy-Item config.example.py config.py }
.\.venv\Scripts\pythonw.exe desktop.py
```
