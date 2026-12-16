# NEXUS

Control a Windows PC from a phone or tablet on the same network. Scan a QR code, approve the device on your PC, and use the dashboard in your browser.

**Platform** · Windows x64

**Desktop** · Python and PySide6

**Web** · Flask, Waitress, Caddy, JavaScript and CSS

## What you can do

| Dashboard area | Controls |
| --- | --- |
| System monitor | Check CPU, memory, storage and battery status. |
| Quick launch | Open configured apps and websites, including VS Code, Chrome and GitHub. |
| Media | Adjust volume, mute audio and control playback. |
| Displays | Switch projection modes and adjust brightness on supported monitors. |
| Windows | Snap, move, minimize, maximize or restore the active window. |
| Devices | Review paired devices and revoke access. |

## Run from source

Use **64-bit Python 3.13** and **Caddy** on Windows. For local HTTPS, make sure `caddy.exe` is on your PATH. Open PowerShell in the project folder.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install PySide6-Essentials Pillow qrcode
if (!(Test-Path config.py)) { Copy-Item config.example.py config.py }
.\.venv\Scripts\python.exe desktop.py
```

The separate desktop dependency command covers earlier checkouts. For subsequent launches, run only the last line.

### Pair your phone

1. Connect the PC and phone to the same trusted network.
2. In NEXUS Control, click **Start Server** and wait for **Server Online**.
3. Click **Pair New Device** and scan the QR code with your phone.
4. Name the device, then approve the matching request on your PC.

The default local HTTPS mode uses Caddy’s private certificate authority. If the browser displays a certificate warning, verify the certificate source before proceeding. Keep router port forwarding off. Only approve devices you recognize.

## Version notes

### Unreleased

### 2.0.0 beta 1 · Local preview

Start with the server stopped. On the PC, enable remote input or file sharing, then start the server. Each permission applies to all paired devices and resets when the desktop application exits. Stop the server to change permissions. Use only on a trusted network.

- **Remote** · Swipe to move, tap to click or scroll with two fingers. Focus a field on the PC before sending text. Avoid sending passwords.
- **Files** · Open the transfer folder in NEXUS Control. Uploads go to Inbox. Put files to share in Outbox, then refresh on the phone. Up to 50 MB per file and 1 GB total Inbox space. Duplicate names are rejected. Check received files before opening them.
- **Workspaces** · Save groups of up to six listed applications per browser. Tap a workspace to launch the group. The Development and Study examples can be removed.

This preview uses the same local database and HTTPS setup as v1. Quit v1 before starting v2. The v1 installer remains separate.

### 1.0.0 · Local build

The Windows build includes the redesigned dashboard, live GPU and network readings, widget visibility settings, confirmed power controls, automatic reconnection, DuckDNS HTTPS, tray controls and optional startup at sign-in.

**Availability** The v1.0.0 source changes and installer are currently local. The GitHub checkout contains the earlier controller. The following instructions apply to the v1.0.0 build.

### Windows setup for v1.0.0

- Run `NEXUS-Setup-1.0.0.exe` and open NEXUS from Start. The unsigned build installs under `%LOCALAPPDATA%\Programs\NEXUS`. Run one copy at a time to avoid port conflicts.
- For trusted HTTPS, choose **Configure DuckDNS HTTPS** before starting the server. Enter your own hostname and token in the desktop app. Windows encrypts the token for your account. The hostname and private IP are published in DNS. Some routers filter private DNS answers.
- Closing the window hides it in the system tray. Choose **Quit NEXUS** from the tray menu to exit. Enable automatic startup only if you want the server to start at Windows sign-in.
- To remove the installed copy, disable startup, quit NEXUS, then remove its installation folder and Start menu shortcut. Removing the data folder clears pairing records and saved settings.

### Developer checks for v1.0.0

For a source build, place a Windows amd64 Caddy build with the DuckDNS module in `data/caddy-duckdns.exe`. Run the following commands with the virtual environment set up. The installer build uses the .NET Framework compiler.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe build_windows.py
```

**Verification** Ten automated tests passed. Chrome and WebKit checks covered desktop and mobile layouts. Physical iPhone acceptance testing remains open.

- [ ] Pair in Safari and check live readings.
- [ ] Test playback, volume, launching Calculator, window snapping and supported brightness controls.
- [ ] Verify widget settings persist and the dashboard reconnects after a Wi-Fi interruption.
- [ ] Cancel each power action and verify that unpairing removes access.

## Keep local data private

Keep tokens, pairing QR codes, private keys, `config.py`, the device database and the `data/` folder out of commits and screenshots.
