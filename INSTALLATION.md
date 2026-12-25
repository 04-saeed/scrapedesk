# Windows installation and upgrades

1. Install Python 3.11 or newer with the Windows launcher or Python on PATH.
   From the project folder check `py -3 --version` or `python --version`.
   If the Windows launcher cannot find a compatible interpreter, start.bat
   checks Python on PATH and returns the setup or application exit code.
2. For an existing installation, close workers and make a private
   [database backup](DATABASE_SCHEMA.md) before an upgrade. Retain the
   original Windows account, credential store and local settings.
3. Double-click `start.bat`. First setup requires internet access for
   dependencies and Chromium. Allow the console to remain open.
4. Open the loopback address printed by the launcher. The default port is
   8000. If busy, check the actual port in `data/port.txt` under the default
   data directory. Keep the host set to 127.0.0.1. ScrapeDesk will not start
   when HOST names any other address, because the dashboard has no login
   (see [security](SECURITY.md)).
5. Try the [local preview](API_DOCUMENTATION.md). Expect six shop titles
   on the first page. No account, paid service or external source is needed.
6. Stop with Ctrl+C in the console. Closing a browser tab alone leaves
   the server running. Schedules depend on the server process.

## Rehearse a clean Windows installation

From a development checkout with Git and pytest, run
`.venv\Scripts\python.exe -m pytest -q tests/windows_install.py`.
This opt-in check needs network access and disk space for a second Python
environment and Chromium in pytest's temporary directory. It copies the
application and example configuration, uses a fresh database and file
credential store, and directs the automatic browser launch to headless
Chromium. It verifies the dashboard, metadata endpoint and database
integrity. It does not exercise the Windows default browser association.

## Rehearse a clean Linux installation

From a development checkout run `python -m pytest -q tests/linux_install.py`.
It copies the application into a temporary folder, runs `bash start.sh`
there, installs the pinned requirements into a new `.venv`, starts the
dashboard, opens it in Chromium, reads `/api/meta` and checks the database.
It also checks that the exit code is passed on and that an old or missing
Python is explained. By default it reuses the Chromium that Playwright
already has on the machine. Set `SCRAPEDESK_FRESH_BROWSER=1` to make it
download a private copy instead.

## If setup fails

Check `data/logs/setup.log` privately. If Python is missing, restart the
terminal after installing it. For missing Chromium run
`.venv\Scripts\python.exe -m playwright install chromium`. If a network
requires a private certificate authority, consult the administrator before
configuring CA_BUNDLE. Leave certificate verification enabled.

If the console says "ScrapeDesk will not start with HOST=...", remove the
HOST line from `.env` or set it to 127.0.0.1. No database was created and no server was started.

For manual setup see [README](README.md). Keep the project in a writable
private folder and exclude local data and settings from version control.
For a clean installation test use a separate working copy with its own data
directory and no copied credentials.

## Linux and macOS

Install Python 3.11 or newer with venv support. From the checkout run
`bash start.sh`. The script chooses python3 or python, checks the
interpreter and invokes launch.py. Manual installation uses
`python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements.txt`,
`.venv/bin/python -m playwright install chromium` and
`.venv/bin/python run.py`. On Linux install missing Chromium system
dependencies through the operating system's approved package process.
Visible login needs a graphical desktop. If the OS credential service
is unavailable, review SECRET_STORE and folder permissions before use.
The Linux steps were run once in a clean folder on Ubuntu 24.04 with Python
3.14.6 (`tests/linux_install.py`; it reused the Chromium that was already
installed, so the Chromium download itself was not exercised). Other Linux
systems and macOS have not been tried.

## Dependencies, backup and restore

Runtime and test pins are in requirements.txt and requirements-dev.txt.
The launcher records successful setup in .venv/installed-requirements.txt.
Compare that stamp when diagnosing setup repeated on every start. Use
`.venv\Scripts\python.exe -m pip check` to diagnose conflicting requirements.
Run the test suite in a disposable checkout before accepting upgrades.

Check the database version before starting a different checkout. The
current migration in app/migrations.py handles user_version 1, moving
legacy API values into the vault. Never open a newer schema in an older
checkout. The original migration does not create a plaintext backup.
Before first launch on existing data, make a private, access-controlled
snapshot using [SQLite backup guidance](DATABASE_SCHEMA.md). Legacy
snapshots can contain readable keys. Keep them encrypted at rest.

A backup of the database is not a backup of the whole data folder. Uploaded data files are in `data/uploads` and the
latest Browser view picture of each run is in `data/screens`; both are plain files (the pictures show whatever the
page showed, so keep them as private as the database). Copy the folder while ScrapeDesk is stopped if you want those too.

To rehearse restoration, stop all instances, preserve the current folder
and restore the selected snapshot into a fresh private folder under the
name scrapedesk.db. Do not mix journal, WAL or shared memory files from
different snapshots. Restore the matching credential store through its
protected recovery method. Confirm integrity and foreign keys before
launch. Use DATA_DIR to select the restored folder and the same application
version. Check saved configurations, run counts and credential access
without launching a scheduled job against a real site. Keep the existing
installation available until the rehearsal succeeds.

## Containers

No supported container image is shipped. Desktop sessions, OS credential
storage and localhost access are platform dependencies. Container deployment
would need a separate test of those boundaries, persistent storage and
process cleanup. Do not expose the local API on a public interface.
