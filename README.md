<h1 align="center">NEXUS</h1>

<p align="center"><b>Your PC. Your devices. One control center.</b></p>
<p align="center">Turn your phone or tablet into a wireless Windows PC controller.<br>Monitor performance, stream your desktop, transfer files and customize dashboards.<br>No mobile app installation required.</p>
<p align="center"><a href="https://github.com/deurai000/NEXUS/releases/latest"><b>Download</b></a> · <a href="#quick-start"><b>Quick Start</b></a> · <a href="#features">Features</a> · <a href="#development">Development</a></p>
<p align="center">
<img src="https://img.shields.io/github/v/release/deurai000/NEXUS?label=Release" alt="Release">
<img src="https://img.shields.io/badge/Platform-Windows-0078D4" alt="Windows">
<img src="https://img.shields.io/badge/Python-3.13-3776AB" alt="Python">
<img src="https://img.shields.io/badge/Backend-Flask-000000" alt="Flask">
<img src="https://img.shields.io/badge/Desktop-PySide6-41CD52" alt="PySide6">
<img src="https://img.shields.io/github/stars/deurai000/NEXUS" alt="Stars">
</p>

| Navigation | Remote Control | System Monitor |
| :---: | :---: | :---: |
| ![Navigation](docs/home.png) | ![Remote](docs/remote.png) | ![Monitor](docs/stats.png) |

*Screenshots from an earlier build using simulated system data.*

## What is NEXUS?

NEXUS connects a Windows desktop application to a browser-based controller. Use a phone or tablet as a wireless touchpad, system monitor, presentation remote, application launcher or personalized control panel. Connections use HTTPS, device pairing and configurable permissions.

## Features

| Category | Capabilities |
|---|---|
| Remote control | Touchpad, keyboard, scrolling and shortcuts |
| Live Desktop | WebRTC streaming, monitor selection, adaptive quality and screenshots |
| Dashboards | Custom pages, themes, widgets, reorder and JSON import/export |
| Monitoring | CPU, GPU, RAM, storage, network, battery and supported temperatures |
| Applications | Discovery, favorites and multi-app workspaces |
| Presentation | Slide navigation and timer |
| Media and displays | Playback, volume, audio output, brightness and projection |
| Files and clipboard | Permission-controlled file transfer and text sharing |
| PC controls | Window management, lock, sleep, restart and shutdown |
| Connectivity | Local discovery, DuckDNS HTTPS and Tailscale |
| Security | QR pairing, local approval, device permissions, expiry and revocation |

## Quick Start

1. Download the Windows x64 installer from [Releases](https://github.com/deurai000/NEXUS/releases). If unavailable, see [Run from source](#run-from-source).
2. Open NEXUS and configure DuckDNS HTTPS or select another [connection mode](#connection-modes).
3. Start the server, select **Pair New Device**, scan the QR code and approve the request on Windows.
4. Open the controller in your browser and customize your dashboard.

> The v5.1.0 installer is unsigned. Verify the release checksum and source tag. Physical-device and end-to-end network testing remain pending.

## Platform Support

Windows x64 is the supported host. Phones, tablets and computers can use compatible browsers, subject to certificate trust and network access. Linux, macOS and Windows ARM64 host support are not currently documented.

## Architecture

```mermaid
flowchart TD
    A[Phone or tablet browser] -->|HTTPS| B[Caddy]
    B --> C[Waitress and Flask]
    C --> D[Windows controllers]
    C --> E[Device authorization and local storage]
    F[PySide6 control center] --> C
    D --> G[Windows OS]
    A <-. WebRTC video .-> D
```

## User Guide

<details>
<summary>Expand detailed operating instructions, connection setup and security guidance</summary>

## Custom dashboards

Open **Dashboards** from the sidebar. Select **New page** for a Study, Developer, Gaming, Work or blank layout. Choose **Edit** to rename a page, change its theme, add or remove widgets and set custom emoji or initials. Drag a handle or use the arrows to reorder widgets. Choose Compact, Wide or Full row, then **Save changes**. Narrow screens stack widgets in one column.

Up to eight pages are saved in this browser for the current NEXUS address. **Export** downloads all layouts as JSON. **Import** validates the file and asks before replacing your pages. Layouts include names and icons. They exclude pairing credentials and live readings. The 25-minute timer resets on reload. Home stays unchanged.

## Live Desktop

On Windows, open **Overview → Share Screen**, choose a paired device and monitor, then approve the ten-minute session. On that device, open **Live Desktop → Connect**. Use **Expand** and rotate the device for landscape. Zoom in and scroll to inspect details. Choose a pointer mode to click or send text to the focused window if Remote input is enabled and permitted.

Video uses a direct WebRTC connection without audio. If UDP is unavailable, NEXUS requests individual images over the paired HTTPS connection. Automatic quality adjusts resolution and frame rate. Screenshots save locally on the viewer. Stop sharing on either device or from the Windows tray. To change monitors, stop and approve a new session.

## What you can do

| Task | How it works |
| --- | --- |
| Control input | Move the pointer, scroll with two fingers or type into the focused window from **Remote**. |
| Give a presentation | Open **Presentation** for large slide buttons, slideshow shortcuts and an elapsed timer. |
| Launch a workspace | Search installed apps, pin up to eight favorites, or launch a group of up to six apps. |
| Monitor performance | Expand a live chart to inspect CPU, GPU, memory, storage, network traffic, or battery readings. |
| Manage a desk setup | Switch audio output, control playback, adjust supported displays, and snap the active window. |
| Move files and text | Upload to **Inbox**, download from **Outbox**, or share clipboard text after enabling the relevant permission on Windows. |
| Finish a session | Lock, sleep, restart, or shut down the PC from **PC Controls**. |

## Windows control center

Start or stop the server from any tab or right-click the NEXUS tray icon. Hover over the icon to check server status. Closing the window keeps NEXUS running when the tray is available. Choose **Quit NEXUS** to exit.

- **Overview** handles pairing, screen sharing and transfer folders.
- **Permissions** controls access for all paired devices. Stop the server before changing permissions.
- **Devices** lists authorized devices and their last activity. Select **Refresh** to update the list. Select a device and confirm **Revoke access** to require pairing again.
- **Activity** shows recent server messages. Clearing the view leaves the server running.

## Desktop settings

Open **Settings** to configure DuckDNS HTTPS, Windows sign-in, automatic server startup, connection mode, the first network retry delay, light or dark appearance and the number of lines kept in Activity. Activity messages stay in memory. Windows sign-in is a separate Windows setting.

In **Permissions**, enable **Remember permissions on restart** only if you want the selected controls available to all paired devices on future launches. Turning this off removes saved grants immediately and keeps the current choices until you quit.

NEXUS saves preferences locally in `data/preferences.json`. DuckDNS credentials stay separate. If preferences are unreadable or invalid, NEXUS shows Settings, disables remote permissions and skips automatic server startup. Check Activity, correct the file or change a preference to save fresh settings.

## Pair and manage devices

Choose **Pair New Device** in Overview. Scan the QR code within two minutes, enter a recognizable name on the phone and approve the matching request on Windows. Each QR code works once. The phone must finish pairing within three minutes of submitting the request.

**Devices** refreshes automatically while open. **Active now** means an authenticated request arrived in the last 36 seconds. A sleeping phone can remain authorized without showing as active. Revoking a device blocks its next authenticated request. To reconnect, pair again with a new code.

### Device permissions

Choose **Read-only** on the Windows pairing prompt to allow status viewing without control. For an existing device, open **Devices → Edit access** and select individual permissions or shorten its remaining access. Time limits never extend the current expiry. Revocation and access changes apply on the next request. A command already executing may finish.

Existing pairings retain their access after upgrading. Unless you select Read-only, new pairings start with the existing PC-wide controls. Device permissions can restrict those controls further. Read-only devices may still see application names, playback information and system status. They cannot download files, read the clipboard, view the screen or control the PC.

**Activity → Security history** shows the latest 100 of up to 500 local events. Records contain a time, operation, optional device number and result code. Repeated errors are sampled. The log is stored in the local database and can be changed by someone with access to that database. Pairing requests, app launches, workspace launches, power actions and removal requests have per-address limits. Wait a minute after a rate limit.

The installer protects the session key using Windows user credentials. On first start it migrates a matching legacy key after verifying the protected copy. Keep the same Windows account and PC. For source installs, compare your existing local configuration with `config.example.py` to adopt protected storage.


- **On your phone**, open Settings → View this device to review or remove your own authorization. Use **Devices** on Windows to revoke another phone or tablet.
- **On Windows**, enable **Control mouse, keyboard and windows** before starting the server to use window commands. File sharing and clipboard access remain separate choices.
- NEXUS pauses remote input during Windows approval prompts for pairing, screen sharing, device revocation and application removal. Complete the prompt using your PC, then retry the command.
- After upgrading, reload any open controller pages once to refresh the browser session. Paired devices keep their existing authorization.

## Share files and clipboard text

Stop the server in NEXUS Control and enable file sharing, clipboard access or both. Restart the server and open **Files** on the paired device.

- **Send to PC** lets you review filenames and sizes before uploading to Inbox. Each supported file must be nonempty and at most 50 MiB. Existing files are never overwritten. Stop a batch after the current file or retry the remaining files without resending successful uploads.
- **From PC** lists supported files you place in Outbox. On Windows, choose **Open Inbox and Outbox folder**. Move files out of Outbox when you no longer want them shared.
- **Shared clipboard** exchanges text only on request. **Clear text** clears the page, leaving both system clipboards alone. Hiding the page or losing the connection also clears the text field.

The last 30 transfer results, including filenames, are stored in this browser. Use **Clear** under Transfer history to remove them.

## Power and displays

In NEXUS Control on Windows, stop the server and enable **PC power controls** or **Display projection** before restarting the server. Both are off by default. The switches apply to all paired devices until you quit NEXUS unless you opt to remember permissions.

Use **PC Controls** to lock, sleep, restart or shut down. Save your work first. In **Displays**, check the active screens and adjust brightness on supported monitors. Confirm projection changes on the phone. Connect another monitor before choosing **Second only**. Use **Windows** to snap, move or minimize the focused window, and **Media** to change audio output.

## Manage applications

Open **Applications** to search installed Windows apps and web shortcuts. **Refresh** rescans Windows. Use **Edit favorites** to pin up to eight items in this browser.

Choose **New workspace**, tap up to six apps in launch order, then select **Continue**. Name and save the group in **Workspaces**. Tap a saved group to launch it. If an app is missing, edit the group to remove or replace it.

## Use the touchpad

Enable **Remote input** on Windows before starting the server. Open **Remote** and slide one finger to move the pointer. Tap to click, tap with two fingers to right-click, or slide two fingers to scroll. Use **Double** for a double-click. Adjust **Speed** to change sensitivity on this device.

For a drag, position the pointer first. Tap **Drag**, swipe once and lift your finger. Windows performs the whole drag on release. Tap **Drag** again before swiping to cancel. Switching away from the page or losing the connection clears unfinished gestures.

## Use the keyboard

In **Remote**, focus an editable field on your PC, type on the phone and tap **Send**. Use **Enter** for a new line. Open **Function keys** for F1–F12 or **Shortcuts** for common editing commands and app switching.

Tap **Ctrl**, **Shift** or **Alt**, then an enabled key. For example, **Ctrl + Shift + Right** selects the next word in many editors. Modifiers apply to one key only. Tap a selected modifier to cancel it. Switching away or disconnecting clears the selection. Sending text always types it literally.

## Give a presentation

Enable **Remote input**, focus your deck in PowerPoint on Windows and open **Presentation** from the menu. **Start show** sends F5 and **From current** sends Shift + F5. **Previous** and **Next** send Page Up and Page Down. **End show** sends Esc. For slides already open in a browser, **Browser fullscreen** sends F11. These keys go to the focused PC window. NEXUS cannot confirm which slide is visible.

Starting a show starts a fresh timer if it is stopped. Ending the show pauses it. You can also start, pause, resume or reset the timer separately. Pause before resetting. The timer stays in this browser tab and can keep running through a disconnect.

## Read the System Monitor

Tap a graph to see the minimum, average and maximum of up to 60 recent samples. Network speed combines download and upload across adapters. The arrows show each direction separately. Memory and system drive capacity use GiB. Battery time appears when Windows supplies an estimate.

CPU and GPU temperatures appear when a running Libre Hardware Monitor or Open Hardware Monitor exposes supported sensors through WMI. NEXUS shows the hottest matching reading for each category. Drive temperature, when available, is the highest reported by Windows across physical drives. A dash means no reading is available.

## Control media

Open **Media** to play or pause, skip tracks, stop playback, adjust volume, mute or switch audio outputs. The page shows the current title, artist and playback state when Windows shares them. Paired browsers can read these details. If a player does not report its status, NEXUS still sends Windows media keys. The active player decides which commands it supports.

## Connect your first device

Both devices need to reach each other. For a phone browser without a local certificate, the DuckDNS setup below requires internet access for DNS and certificate setup. See [Connection modes](#connection-modes) for alternatives.

1. On Windows x64, check [Releases](https://github.com/deurai000/NEXUS/releases) for a NEXUS setup executable. Installers include Python and are **unsigned**. If a release only contains source files, follow [Run from source](#run-from-source).
2. Open **NEXUS** from Start. Choose **Settings → Configure DuckDNS HTTPS** and supply your own DuckDNS hostname and token.
3. When **Server Online** appears, select **Pair New Device**. Scan the QR code within two minutes and name your device in the browser.
4. Check the request on the PC. Approve only the device you just paired. Open the navigation menu on your phone to choose a control.

Closing the desktop window leaves NEXUS in the system tray. Use **Quit NEXUS** to exit. Starting the server at Windows sign-in is optional.

## Connection modes

Stop the server, open **Settings → Connection** on Windows, choose a mode and restart. Use the new pairing QR code if the hostname changes. NEXUS keeps each hostname's browser authorization separate.

| Mode | When to use it |
| --- | --- |
| Automatic | Keeps the previous setup. Uses DuckDNS when configured or `nexus.local` otherwise. |
| Local discovery | For multiple PCs on one trusted LAN. Each PC advertises a name derived from its Windows computer name. Choose distinct computer names. The browser must resolve local names and trust each PC's Caddy root. |
| Tailscale | For private access on a tailnet. Requires Tailscale on Windows and the controller device. NEXUS listens only on the PC's Tailscale IPv4 address in this mode. |

For Tailscale, connect both devices, enable MagicDNS and HTTPS certificates, then allow access to the PC on TCP port 8443 in your tailnet policy. The standard Windows installation is detected under Program Files. [Tailscale HTTPS](https://tailscale.com/kb/1153/enabling-https) publishes the device hostname in public certificate logs. [Caddy obtains the certificate from Tailscale](https://tailscale.com/kb/1190/caddy-certificates). NEXUS does not enable Funnel or router port forwarding. Pairing, Windows approval and permissions still apply.

Open **My PCs** on a paired controller to check the current PC's response time, save a dashboard address or open another PC. Nearby results require Local discovery on both PCs and multicast DNS on the LAN. Verify the displayed address on the target PC before pairing. Saved links are local to this browser and site. Removing a link does not revoke authorization.

## HTTPS and local networking

Use the hostname in the pairing QR code. Each mode listens on port 8443 on its selected IPv4 address. The Flask backend stays on `127.0.0.1:5000`. Keep router port forwarding disabled. NEXUS does not change router settings.

- **DuckDNS** requires the hostname to resolve only to the selected PC address. If startup fails, check for stale A or AAAA records, router DNS filtering and the PC clock.
- **Automatic without DuckDNS** uses `https://nexus.local:8443/` and local discovery on the selected interface. It requires a device that already trusts this PC's Caddy certificate authority. Direct IP URLs are no longer offered. Setup does not add a trusted root. If the browser shows a certificate warning, stop and use the DuckDNS setup above.
- **Server Online** means the PC verified the certificate chain and hostname at startup. Each phone or tablet must also trust the certificate. A private address alone does not establish that a network is safe.

## Upgrade or uninstall on Windows

- **Upgrade** by choosing **Quit NEXUS** in the system tray, then running the new setup executable. Setup checks the bundled runtime before replacing an existing installation. Use the same Windows account. No separate Python installation is required.
- **Uninstall** from **Windows Settings → Apps → Installed apps → NEXUS**. Setup removes the bundled program, Start menu shortcut and matching Windows sign-in entry. Older releases need an upgrade to v3.3.0 or later to add this option.
- **Data stays on this PC** in `%LOCALAPPDATA%\Programs\NEXUS\data`. Reinstalling reuses preferences, remembered permissions, authorized devices, DuckDNS credentials and transfer folders. Before giving away a PC, revoke devices and remove private data separately. Extra files outside this folder may be retained in a sibling `NEXUS.previous-*` directory.
- **Verify a build** with `NEXUS-Setup-5.1.0.exe --verify`. This runs the lifecycle checks using a temporary installation, test registry keys, sample data and a temporary shortcut. Exit code 0 indicates success.

## Release integrity

**v5.1.0 is unsigned.** Compare the installer SHA-256 with its GitHub release digest and check the source tag. A matching checksum alone cannot establish the identity of the publisher.

For future signed builds, maintainers can use `Sign-Release.ps1` with the installer, certificate thumbprint and timestamp server. It requires a code-signing certificate in the current Windows user store. Run `Verify-Update.ps1` with the installer, independently obtained expected SHA-256 and trusted publisher certificate thumbprint. It checks the checksum, Windows signature, timestamp, publisher and product version without running the installer. It rejects unsigned releases including this one. Successful publisher signing and verification remain pending.

## Security and privacy

Treat a paired device as a remote control for your signed-in Windows session. Someone using it could interact with open applications and interrupt work.

- **Keep access local.** Leave router port forwarding disabled. DuckDNS publishes the PC's local IP address in DNS. Never proceed through a certificate warning.
- **Protect pairing details.** Keep QR codes, tokens, and the local `data/` directory private. Review paired devices in **Devices** and revoke access for lost or unused devices.
- **Limit permissions.** Stop the server before changing remote input, file transfer, or clipboard permissions. Enable only what you need, then restart the server. These permissions apply to all paired devices and reset when NEXUS quits unless you opt to remember them.
- **Review removal requests on Windows.** App removal requires local approval within 90 seconds. Remote input pauses during review. Decline unexpected requests. Uninstalling may remove app data or affect other apps in the same package.
- **Weather is optional.** Choosing a city enables weather requests to [Open-Meteo](https://open-meteo.com/).


</details>

## Development

## Run from source

Install Python 3.13 on Windows x64. Place a Windows amd64 Caddy build containing the [DuckDNS module](https://github.com/caddy-dns/duckdns) at `data/caddy-duckdns.exe` in the cloned repository. Run the following in PowerShell from the repository root.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path config.py)) { Copy-Item config.example.py config.py }
.\.venv\Scripts\pythonw.exe desktop.py
```

Continue from step 2 above. Keep local configuration, generated keys, and the device database out of Git.

### Check a source installation

Keep `HOST` at `127.0.0.1` and `PORT` at `5000` so the desktop client and proxy can reach Flask. The example configuration generates a local session key. If you supply `NEXUS_SECRET_KEY`, use a randomly generated secret of at least 32 characters.

Run these checks from the project root in PowerShell before starting the server.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

### Verify pairing on Wi-Fi

Open the HTTPS address on an unpaired phone. NEXUS should show pairing instructions. Scan a fresh QR code, enter a device name and approve it on Windows. If Wi-Fi drops while approval is pending, the phone retries status checks for up to three minutes. After rejection or expiry, scan a new code.

Open `/api/health` on the same HTTPS origin in the paired browser. It should report `online`. An unpaired or revoked browser should receive HTTP 401 from `/api/health`, `/api/connection` and `/api/system`.

## How it works

The mobile browser connects over HTTPS to Caddy. Caddy forwards requests to Waitress and Flask on the PC's loopback interface. The Windows desktop app manages pairing, server startup, and local approvals.

| Component | Responsibility |
| --- | --- |
| [Desktop app](desktop.py) | PySide6 control panel, system tray, and server lifecycle |
| [Web app](app.py) | Flask routes, session checks, and request validation |
| [Controllers](controllers/) | Pairing, device authorization, and Windows integrations |
| [Templates](templates/) and [static assets](static/) | Browser interface, touch gestures, and charts |
| [Tests](tests/) | Pairing, permission checks, file transfers, and controller behavior |

## v4.3.0 verification

Automated checks cover connection selection, discovery, authorization and private routing. Simulated PCs discovered one another on loopback. Chrome checks used simulated responses. Real LAN changes, phone and tablet pairing, live DuckDNS issuance and end-to-end Tailscale access still need hardware testing.

## v4.2.0 stability baseline

- **Connection recovery** runs automatically. Choose **Retry now** on the phone or in NEXUS Control to check again sooner. On Windows, **Stop Server** cancels a scheduled restart.
- **Applications** retries a failed list read when connectivity returns. It does not replay launch commands. Repeated taps on the same app within 750 milliseconds count as one launch.
- **Regression checks** use `python -m unittest discover -s tests` and `node --test tests/*.test.js` in a disposable Windows checkout with the project dependencies and example configuration. Installer verification uses temporary folders and registry entries.
- **Known limits** include an unsigned installer and browser checks using simulated devices. Real phone and tablet checks, live DuckDNS certificate issuance and a clean Windows installation are still pending. For a device check, pair over HTTPS, launch an app, disconnect and restore Wi-Fi, then verify that the app does not launch twice and the controller reconnects. Confirm touch input and file sharing only with the relevant Windows permissions enabled.

## Troubleshooting

- **Cannot reconnect after a network change?** Confirm both devices are on the same trusted network. Allow time for DuckDNS to update and verify the hostname.
- **Port 5000 is busy or an older version opens?** Quit NEXUS from the system tray, then launch a single copy and check its version.
- **An app is missing?** Select **Refresh** in Applications. Portable apps and shortcuts with custom arguments may require manual launch.
- **A control is disabled?** Check permissions in the Windows controller. A pending app removal request also pauses remote input.


## Development Roadmap

Proposed improvements, not currently available features:

- [ ] Expanded dashboard widgets and advanced layout editor
- [ ] AI coding session and GitHub activity monitoring
- [ ] Macros and automation rules
- [ ] USB connectivity
- [ ] Smart home integrations
- [ ] Wake-on-LAN
- [ ] Native mobile companions
- [ ] Linux and macOS host support
- [ ] Signed Windows installers
- [ ] Expanded physical-device testing

## Contributing

Report bugs or suggest features through [Issues](https://github.com/deurai000/NEXUS/issues). Include your NEXUS version, Windows version, browser and connection mode. Remove private credentials and pairing tokens from logs.

## Star History

<a href="https://www.star-history.com/#deurai000/NEXUS&Date"><picture><source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=deurai000/NEXUS&type=Date&theme=dark"><img alt="NEXUS star history" src="https://api.star-history.com/svg?repos=deurai000/NEXUS&type=Date"></picture></a>

## Author

**Samir Rai** · [GitHub](https://github.com/deurai000) · [LinkedIn](https://www.linkedin.com/in/samir-rai-0b22ab363/)

<p align="center"><b>NEXUS</b><br>Your PC. Your devices. One control center.</p>
