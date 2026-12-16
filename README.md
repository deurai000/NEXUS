# NEXUS 1.0.0

Windows x64 PC controller with a mobile web dashboard. Pair on a trusted private network.

## Windows installation

Run NEXUS-Setup-1.0.0.exe and open NEXUS from Start. This unsigned local build installs under %LOCALAPPDATA%\Programs\NEXUS for your Windows account. Do not run the installed copy alongside the source checkout. They use the same ports. The installer will not overwrite an existing installation.

Choose Configure DuckDNS HTTPS and enter your own full DuckDNS name and token. Windows encrypts the token for the current user. DNS publishes the PC's private IP, and the certificate hostname is public. Use a dedicated hostname. The default local certificate mode requires trusting the local Caddy root on each client.

Click Start Server. When online, click Pair New Device and scan the QR code with a phone on the same network. Approve only requests you recognize. Paired clients can launch apps and shut down your PC. Revoke devices from My PC. Keep router port forwarding off. Network changes restart the proxy and refresh DuckDNS. A router filtering private DNS answers can prevent pairing.

Close hides NEXUS to the tray. Click its icon to restore it or choose Quit NEXUS to stop it. Windows sign-in startup is optional and starts the server automatically. To remove the installed copy, uncheck startup, quit, and remove the installation folder and Start menu shortcut. Removing data clears pairing records and saved settings.

## Development

Use 64-bit Python 3.13 in a virtual environment. Install requirements.txt with pip and copy config.example.py to config.py on a fresh checkout. Put a Caddy Windows amd64 build with github.com/caddy-dns/duckdns in data/caddy-duckdns.exe. Run python desktop.py. Run python -m unittest discover -s tests to check core behavior. Run python build_windows.py to build the installer with the .NET Framework compiler.

## iPhone acceptance checks

Pair in Safari. Check live GPU, CPU, RAM, network and disk readings. Try a reversible volume change, playback controls, launching Calculator, window snapping, brightness on supported monitors and widget persistence. Return after locking the phone and after reconnecting Wi-Fi. Check the cancel path for each power action. Save work before deliberately testing sleep, restart or shutdown. Verify unpairing removes access.
