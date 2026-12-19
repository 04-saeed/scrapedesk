# Windows installation and upgrades

1. Install Python 3.11 or newer with the Windows launcher or Python on PATH.
   From the project folder check `py -3 --version` or `python --version`.
2. For an existing installation, close workers and make a private
   [database backup](DATABASE_SCHEMA.md) before an upgrade. Retain the
   original Windows account, credential store and local settings.
3. Double-click `start.bat`. First setup requires internet access for
   dependencies and Chromium. Allow the console to remain open.
4. Open the loopback address printed by the launcher. The default port is
   8000. If busy, check the actual port in `data/port.txt` under the default
   data directory. Keep the host set to 127.0.0.1.
5. Try the [local preview](API_DOCUMENTATION.md). Expect six shop titles
   on the first page. No account, paid service or external source is needed.
6. Stop with Ctrl+C in the console. Closing a browser tab alone leaves
   the server running. Schedules depend on the server process.

## If setup fails

Check `data/logs/setup.log` privately. If Python is missing, restart the
terminal after installing it. For missing Chromium run
`.venv\Scripts\python.exe -m playwright install chromium`. If a network
requires a private certificate authority, consult the administrator before
configuring CA_BUNDLE. Leave certificate verification enabled.

For manual setup see [README](README.md). Keep the project in a writable
private folder and exclude local data and settings from version control.
For a clean installation test use a separate working copy with its own data
directory and no copied credentials.
