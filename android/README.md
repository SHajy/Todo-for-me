# Android (WebView wrapper)

Kotlin / Gradle project. The app shows the Django UI in a WebView and adds:
pull-to-refresh, back navigation, persistent login (cookies), offline error page,
**Share -> Todo** (POST `/api/v1/quick-add/` with a `client_id` UUID using the WebView session),
a WorkManager reminder poller (`/api/v1/reminders/due/`, falls back to one daily summary on 404)
and a "Bugun" home-screen widget (`/api/v1/tasks/?view=today`).

* Default server: `http://10.0.2.2:8765` (emulator -> host loopback). Real phone: Menu -> Settings, enter `http://<PC-LAN-IP>:8765`
  (start the PC side with `windows\baslat.bat lan`). Build-time default: `gradle assembleDebug -PserverUrl=http://192.168.1.20:8765`.
* Languages: English, Turkish, Russian (`res/values*/strings.xml`).
* Build: open `android/` in Android Studio, or `gradle assembleDebug` (JDK 17, Android SDK 34). CI: `.github/workflows/android.yml`.
* The Gradle wrapper jar is not committed; use Android Studio or `gradle wrapper` once.
