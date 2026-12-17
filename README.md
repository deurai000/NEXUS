# NEXUS

Use your phone or tablet as a control panel for a nearby Windows PC. NEXUS runs on the PC and opens in your mobile browser over the same trusted local network.

**[Download v4.1.0 for Windows x64](https://github.com/deurai000/NEXUS/releases/download/v4.1.0/NEXUS-Setup-4.1.0.exe)** | [Release notes and previous versions](https://github.com/deurai000/NEXUS/releases)

## Install and pair

1. Run `NEXUS-Setup-4.1.0.exe` and open **NEXUS** from the Windows Start menu. The unsigned installer includes Python and leaves existing installations untouched.
2. Connect both devices to the same trusted network. On the PC, select **Configure DuckDNS HTTPS** and enter your own [DuckDNS](https://www.duckdns.org/) hostname and token.
3. Enable only the permissions you need for remote input, file sharing or clipboard access. They apply to all paired devices and reset when you quit NEXUS.
4. Click **Start Server** and wait for **Server Online**.
5. Click **Pair New Device**, scan the QR code within two minutes, name your device and approve the matching request on Windows.

Keep your DuckDNS token and pairing QR code private. DuckDNS publishes the PC's local IP address in DNS. Leave router port forwarding off.

## Using NEXUS

Home shows the clock, day and date. Tap **Set weather location** to choose a city. NEXUS saves it in your browser and uses [Open-Meteo](https://open-meteo.com/) for weather. The bottom-left corner shows connection status and a shortcut to PC controls.

Tap **☰** in the top-left corner to open a feature on its own page.

| Page | What you can do |
| --- | --- |
| Applications | Launch apps and choose up to eight favorites. |
| System Monitor | Tap a CPU, GPU, RAM, storage, network or battery graph to expand it. Tap again to restore it. |
| Remote | Use the touchpad, type text or control a presentation. |
| Media | Control playback, volume and audio output. |
| Files | Upload to Inbox, download from Outbox or share clipboard text. |
| Displays | Change projection mode or adjust brightness on supported monitors. |
| Windows | Move, snap or minimize the active window. |
| Workspaces | Save and launch groups of up to six apps. |
| PC Controls | Lock, sleep, restart or shut down the PC. |
| Settings | Change the weather city, review permissions or manage paired devices. |

**Coming from v4.0?** The new menu replaces the More tab. Automations, My PCs, Live Screen and Widget Studio are no longer in the menu. Leave scheduling disabled on Windows if you have saved schedules you don't want to run.

## Troubleshooting

- **Connection is not private** — Check that your DuckDNS hostname resolves to this PC's local address. Wait for **Server Online** and scan a fresh QR code. Do not bypass the certificate warning.
- **Port 5000 is occupied or the old version opens** — Closing the window keeps NEXUS in the system tray. Right-click its tray icon, choose **Quit NEXUS**, then open one copy and check the version in the title bar.
- **Remote or Files is unavailable** — Stop the server, enable the required permissions on Windows and start it again. Select **Open Inbox and Outbox folder** on the PC to access transferred files.

## Run from source (optional)

**v4.2.0 source preview** adds automatic discovery of desktop and Microsoft Store apps registered with Windows. Open **Applications** to search, select **Edit favorites** or tap **Refresh** after installing a program. **Workspaces** uses the same list. Icons come from your PC. Portable programs and shortcuts that require custom arguments may be missing. The download above is still v4.1.0.

Use Windows x64 and Python 3.13. Place a Windows amd64 Caddy build with the [DuckDNS module](https://github.com/caddy-dns/duckdns) at `data/caddy-duckdns.exe`. Run these commands in PowerShell from the project root.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path config.py)) { Copy-Item config.example.py config.py }
.\.venv\Scripts\pythonw.exe desktop.py
```
