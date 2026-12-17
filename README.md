# NEXUS 4.0.0

Control a Windows PC from a paired browser over HTTPS.

## Automations and My PCs

Open More → Automations. On Windows, enable scheduled workspaces before starting the server. It is off by default. Each job stores a workspace snapshot with a weekly schedule using the PC clock. The PC must be awake and running NEXUS. The phone can disconnect. Missed runs are skipped. To avoid duplicates, a schedule runs at most once per calendar day, even if edited. Only its creator can change or delete it. Unpairing or expiry disables the device’s schedules. Pause or delete to cancel remaining steps. Use only with trusted devices.

Share the selected workspace to the PC library. Another paired device can import a copy of its apps, delay, volume and brightness. Importing never runs it. History shows up to 30 recent results.

My PCs stores HTTPS shortcuts locally in the browser for this dashboard. Use distinct trusted hostnames for each PC, pair separately, and save the other dashboard’s origin without a path or token. Open PC shows a confirmation page on the destination. No account, credentials or pairing cookies are shared. Shortcuts do not discover machines automatically.

## Live Screen

1. Pair your device and open **More → Live Screen** or the desktop sidebar.
2. On Windows, choose **Share Screen**, then select the paired viewer and monitor. Confirm only if everything on that display can be shared, including notifications.
3. Tap **Connect**. Choose a quality and refresh limit, expand the image or save the displayed frame as a JPEG. This is a sequence of still frames, up to 9 fps, without sound.
4. For interaction, enable mouse and keyboard on the PC before server startup. The viewer starts in view-only mode. Select a pointer action and tap a position. Focus a field before sending text. Existing input permissions apply to all paired devices independently of screen viewing.
5. Stop sharing on either device or in the Windows tray. Approval expires after ten minutes. Leaving the viewer requests a stop. After a network interruption, use the PC stop button to end access immediately.

## Widget Studio

Move Home cards with the grips or arrows. Choose normal, wide or full width. Phones stack cards vertically. Save named layouts, export and import JSON or reset the current layout. Shortcuts can launch listed applications or open NEXUS pages. Layouts stay in the current browser.

## Earlier features

- Server startup and proxy reloads run without a console window. For source checkouts, launch desktop.py with .venv/Scripts/pythonw.exe.

- Home has favorite apps, quick workspaces, system readings, media, display and power controls. Widget Studio chooses visible cards.
- Use the sidebar or Home, Remote, Files, Workspaces and More on mobile. More includes Applications, System Monitor, Media, Displays, Windows, Widget Studio and Settings.
- Remote adds double-click, speed, drag, keyboard shortcuts and slide controls. Position the cursor first, select Drag, swipe and release to drop. Expand gives more touchpad space.
- Files handles multiple uploads, progress, 30 recent transfers per browser, Outbox downloads and explicit clipboard text exchange. Limit 50 MB per file and 1 GB per Inbox. Rename duplicate files before uploading.
- Workspaces save up to six apps, icons, colors, brightness, volume and launch delays per browser. Keep the page open during delayed launches. Blank levels leave current settings unchanged.

## Windows setup

Quit previous instances. For a fresh x64 installation use the unsigned NEXUS-Setup-4.0.0.exe and open NEXUS from Start. Existing installations are left untouched. For a source checkout use desktop.py and the project virtual environment instead.

Configure DuckDNS HTTPS with your own hostname and token if needed. DNS publishes the private IP and certificate hostname. Local certificate mode requires trusting the local Caddy root. Keep port forwarding off.

Enable only needed mouse and keyboard, file and clipboard permissions before starting the server. They apply to all paired devices, can be changed after stopping the server and reset on desktop app exit. Clipboard access can expose sensitive text. Use only on a trusted network and approve only recognized devices.

Start Server, wait for Server Online and choose Pair New Device. Scan the QR code and approve the matching request. Use the PC transfer folder to access Inbox and Outbox. Verify received files before opening. Quit NEXUS from the Windows tray to stop it.

## Development

Use Python 3.13 x64. Install requirements.txt in a virtual environment. Copy config.example.py to config.py on first setup. Put a Windows Caddy build with github.com/caddy-dns/duckdns in data/caddy-duckdns.exe. Run python desktop.py. Use python -m unittest discover -s tests and python build_windows.py with the .NET Framework compiler.

Keep data, keys and tokens out of Git. Verify real iPhone input, transfers, audio and reconnection before wider distribution.
