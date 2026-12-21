# Windows

Runs the app locally on your PC (single user, SQLite) and opens it as a desktop-style window.

| File | What it does |
| --- | --- |
| `kur.bat` | First-time setup: virtual env, packages, database, static files, owner account prompt |
| `baslat.bat` | Starts the server hidden (no console window) and opens `http://127.0.0.1:8765` (Edge app window if available, else default browser). `baslat.bat lan` also listens on your LAN so the Android app can reach it |
| `durdur.bat` | Stops the server |
| `guncelle.bat` | `git pull` (if git exists), update packages, migrate, restart |
| `kisayol-olustur.bat` | Creates a **Todo** shortcut on the desktop (uses `todo.vbs`, so no black window) |
| `todo.vbs` | Hidden launcher used by the shortcut and by `baslat.bat` |

Messages are shown in Turkish, English or Russian following the Windows display language
(override with `set TODO_LANG=ru`). Logs: `windows\logs\sunucu.log`. Port: `set TODO_PORT=9000` before starting.

Requirements: Python 3.12+ (tick "Add python.exe to PATH"). No Node.js needed - compiled CSS/JS are in the repo.
For the phone: run `baslat.bat lan`, allow Python in Windows Firewall, then enter `http://<PC-IP>:8765` in the Android app settings.
