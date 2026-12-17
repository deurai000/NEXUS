# NEXUS

Control a Windows PC from a phone or tablet on the same network. Scan a QR code, approve the device on Windows, and open the dashboard in your browser.

> **Version status** — The latest local build is **4.0.0**. GitHub’s `main` branch still contains the original controller source. The version history below documents local development through v4. Cloning `main` alone will not give you the v4 features or installer.

[Get started](#get-started) · [Troubleshooting](#troubleshooting) · [Version history](#version-history) · [Development](#development)

## Get started

### Open the Windows controller

- **Already set up?** Double-click **NEXUS Control** on the desktop, or open **NEXUS** from Start if you used the installer. You can run it without VS Code.
- **Fresh v4 installation?** Use the unsigned local Windows x64 installer `NEXUS-Setup-4.0.0.exe`. It leaves an existing installation untouched. Keep only one copy of the controller running.
- **Checking your version?** Look at the title bar above **Start Server** in the Windows app. The current local build reads **NEXUS Control · 4.0.0**.

### Connect a phone or tablet

1. Connect both devices to the same trusted network.
2. For the first DuckDNS setup, select **Configure DuckDNS HTTPS** and enter your own hostname and token on the PC. Skip this step if the existing configuration works.
3. Enable only the permissions you need. Mouse and keyboard, file sharing, clipboard access, and scheduled workspaces are separate options.
4. Click **Start Server** and wait for **Server Online**.
5. Click **Pair New Device**. Scan the QR code within two minutes, name the device, and approve the matching request on Windows. Pending requests expire after three minutes.

On a phone, use **Home**, **Remote**, **Files**, **Workspaces**, and **More**. On larger screens, use the sidebar.

### Use v4

| Goal | Where to go | What to expect |
| --- | --- | --- |
| Start a workspace automatically | **More → Automations** | Choose a workspace, weekdays and a time on the PC clock. Enable scheduling on Windows first. |
| Share a workspace | **Automations → Shared workspaces** | Another paired device can import a copy. Importing it does not launch the apps. |
| Switch computers | **More → My PCs** | Save each trusted HTTPS address without a path or pairing code. Pair separately with each PC. |
| View a monitor | **More → Live Screen** | On Windows, click **Share Screen**, choose the viewer and monitor, then approve. Tap **Connect** in the browser. |
| Customize Home | **More → Widget Studio** | Move and resize cards, create shortcuts, and save or export layouts. Phones stack cards vertically. |

Schedules run on the PC even when the browser is closed. The PC must be awake with NEXUS running. Missed runs are skipped. A schedule stores a copy of the workspace and runs at most once per calendar day. Edit the schedule to pick up later workspace changes. Only its creator can edit, pause or delete it.

## Troubleshooting

These are the issues encountered while building and upgrading NEXUS.

### “Your connection is not private”

**What happened.** The original `nexus.local` setup used Caddy’s private certificate authority. The phone did not trust that certificate.

**What worked.** We configured a DuckDNS hostname, pointed it to the PC’s private network address, and used Caddy’s DuckDNS module to obtain a publicly trusted certificate. The HTTPS health check passed, and the phone connected without manually installing a certificate.

For a new setup, configure DuckDNS on Windows, wait for **Server Online**, and scan a fresh QR code. If the warning persists, check that the hostname matches and resolves to the correct PC. Some routers filter DNS answers that contain private addresses. Do not bypass the warning or enable router port forwarding.

### “Port 5000 is occupied” or “Another server may already be running”

**What happened.** An older beta server kept running after its window closed. It held port `5000` for Flask and `8443` for Caddy, preventing v3 from starting.

**What worked.** We identified the old NEXUS server, stopped it, verified both ports were free, and started the new version. The dashboard returned **Server Online**.

1. Open the **^** menu beside the Windows clock. Right-click the NEXUS icon and select **Quit NEXUS**.
2. Wait a few seconds. Open one copy of NEXUS Control and click **Start Server**.
3. If the error persists, run this read-only check in PowerShell.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 5000,8443 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
```

Match the process ID to the **Details** tab in Task Manager. Stop only a confirmed old NEXUS instance. Other applications may also use these ports. If you cannot identify the process, save your work and restart Windows.

### The window still shows the previous version

**What happened.** Closing the window with **X** hid the controller in the system tray. Opening the shortcut again brought back the running copy.

**Fix.** Use **Quit NEXUS** from the tray, then reopen the updated shortcut. If the title still shows the old version, check whether the shortcut points to an older installation or a different source checkout. **Stop Server** stops the backend but leaves the desktop application running.

### A terminal opens when the server starts

**What worked.** Version **2.0.1** switched the launcher to `pythonw.exe` and suppressed extra console windows for the backend and Caddy. Use the desktop shortcut. Logs remain visible in NEXUS Control.

### Automations is missing on the phone

**What we verified.** Windows showed v4.0.0, the server recognized the protected schedules endpoint, and the new dashboard script was available over HTTPS. The cause on the phone was not confirmed.

1. Confirm the Windows title says **4.0.0** and the server is online.
2. Open **More → Automations**. On a larger screen, check the sidebar.
3. If the page is missing, reopen the current PC’s dashboard in the browser. Append `?v=4#automation` to the root URL, for example `https://YOUR-HOST:8443/?v=4#automation`.
4. If the page appears but scheduling is off, stop the server, enable **Allow paired devices to schedule workspace launches on this PC**, and start it again.

The permission controls whether schedules can run. It does not hide the Automations page.

### Files or remote controls are unavailable

Stop the server, select the required permissions on Windows, then restart it. These permissions apply to all paired devices and reset when the desktop app exits.

- **Inbox** receives uploads from the phone. **Outbox** contains files you deliberately make available for download. Click **Open Inbox and Outbox folder** on Windows to find both.
- **Configure DuckDNS HTTPS** changes the connection settings. You do not need it for routine file transfers.
- **Live Screen** starts in view-only mode. Enable mouse and keyboard access before server startup for interaction. Screen approval lasts ten minutes and can be stopped from the Windows tray.

## Version history

| Version | Changes |
| --- | --- |
| **4.0.0** | Weekly workspace schedules, pause and resume, run history, a shared workspace library, and saved links to separately paired PCs. |
| **3.0.0** | Live monitor viewing, display selection, screenshots, pointer and text controls, ten-minute sharing approvals, and Widget Studio with named layouts and JSON import/export. |
| **2.0.1** | Fixed terminal windows opening during server startup and proxy reloads. Kept logs inside NEXUS Control. |
| **2.0.0** | Dedicated pages and mobile navigation, drag and double-click, presentation controls, batch uploads, transfer history, text clipboard sharing, audio output selection, and editable workspaces with delays, brightness and volume. |
| **2.0.0 Beta 1** | Introduced remote mouse and keyboard input, two-way file sharing, saved app groups, and Windows permission switches. |
| **1.0.0** | Redesigned dashboard, CPU/GPU/RAM/storage graphs, network readings, media and display controls, quick launch, power confirmations, DuckDNS HTTPS, reconnect handling, tray operation, optional startup, and Windows installer. |
| **Original controller** | Flask backend, QR pairing, device approval and revocation, local HTTPS, and browser controls for Windows. |

### Verification and limits

The local v4 build passed **30 automated tests**, Chrome and WebKit checks with simulated devices, and installer extraction and runtime verification. Physical-device testing of v4 schedules and switching between two real PCs remains open.

- Live Screen delivers JPEG frames at up to 9 fps without audio.
- File transfers allow up to 50 MB per file and 1 GB in the Inbox. Rename duplicate files before uploading.
- Workspaces support up to six listed applications. Saved PC links, layouts and personal workspaces are browser-local.
- The PC’s private address is published in DNS when using DuckDNS. The certificate hostname is public. Keep tokens, private keys, pairing QR codes, `config.py` and `data/` out of Git and screenshots.

## Development

Use Windows x64, Python 3.13 and a virtual environment. Run these commands from the project root in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path config.py)) { Copy-Item config.example.py config.py }
```

For the **original GitHub checkout**, install the missing desktop dependencies and make sure `caddy.exe` is on PATH.

```powershell
.\.venv\Scripts\python.exe -m pip install PySide6-Essentials Pillow qrcode
.\.venv\Scripts\python.exe desktop.py
```

For the **local v4 source**, place a Windows amd64 Caddy build with the [DuckDNS module](https://github.com/caddy-dns/duckdns) at `data/caddy-duckdns.exe`. Start the controller with `.\.venv\Scripts\pythonw.exe desktop.py`. The following checks and installer build require the newer source. Building the installer also requires the .NET Framework compiler.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe build_windows.py
```

### Maintaining this README

For each release, add a row at the top of **Version history**, update **Version status**, and record what was actually tested. When a problem recurs, add the symptom, confirmed cause if known, and the recovery steps under **Troubleshooting**.
