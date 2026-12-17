# NEXUS 2.0.1

Control a Windows PC from a paired browser over HTTPS.

## Release notes

- Server startup and proxy reloads run without a console window. For source checkouts, launch desktop.py with .venv/Scripts/pythonw.exe.

- Home has favorite apps, quick workspaces, system readings, media, display and power controls. Widget Studio chooses visible cards.
- Use the sidebar or Home, Remote, Files, Workspaces and More on mobile. More includes Applications, System Monitor, Media, Displays, Windows, Widget Studio and Settings.
- Remote adds double-click, speed, drag, keyboard shortcuts and slide controls. Position the cursor first, select Drag, swipe and release to drop. Expand gives more touchpad space.
- Files handles multiple uploads, progress, 30 recent transfers per browser, Outbox downloads and explicit clipboard text exchange. Limit 50 MB per file and 1 GB per Inbox. Rename duplicate files before uploading.
- Workspaces save up to six apps, icons, colors, brightness, volume and launch delays per browser. Keep the page open during delayed launches. Blank levels leave current settings unchanged.

## Windows setup

Quit previous instances. For a fresh x64 installation use the unsigned NEXUS-Setup-2.0.1.exe and open NEXUS from Start. Existing installations are left untouched. For a source checkout use desktop.py and the project virtual environment instead.

Configure DuckDNS HTTPS with your own hostname and token if needed. DNS publishes the private IP and certificate hostname. Local certificate mode requires trusting the local Caddy root. Keep port forwarding off.

Enable only needed mouse and keyboard, file and clipboard permissions before starting the server. They apply to all paired devices, can be changed after stopping the server and reset on desktop app exit. Clipboard access can expose sensitive text. Use only on a trusted network and approve only recognized devices.

Start Server, wait for Server Online and choose Pair New Device. Scan the QR code and approve the matching request. Use the PC transfer folder to access Inbox and Outbox. Verify received files before opening. Quit NEXUS from the Windows tray to stop it.

## Development

Use Python 3.13 x64. Install requirements.txt in a virtual environment. Copy config.example.py to config.py on first setup. Put a Windows Caddy build with github.com/caddy-dns/duckdns in data/caddy-duckdns.exe. Run python desktop.py. Use python -m unittest discover -s tests and python build_windows.py with the .NET Framework compiler.

Keep data, keys and tokens out of Git. Verify real iPhone input, transfers, audio and reconnection before wider distribution.
