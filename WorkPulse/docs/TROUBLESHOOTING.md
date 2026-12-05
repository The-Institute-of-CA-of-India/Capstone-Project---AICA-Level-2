# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `WorkPulse_Setup.bat` says Python not found | Python missing or not on PATH | Install Python 3.10+ from python.org and tick **Add python.exe to PATH**. Disable the *App execution aliases* for python in Windows Settings if the Microsoft Store opens. |
| Package installation fails | No internet, proxy or firewall | Check `logs\setup.log`. Behind a proxy, run `set HTTPS_PROXY=http://proxy:port` first. Delete `.venv` and run setup again. |
| "A required package failed to import" | Broken or partial venv | Delete the `.venv` folder and run setup again. |
| Nothing is tracked / "Foreground tracking needs Windows" | Running on a non-Windows OS, or monitoring paused/scheduled off | WorkPulse tracks on Windows 10/11. Check the PAUSE button, Settings → General → master switch, and the schedule. |
| Some apps show 0 time | App is excluded, or it ran elevated while WorkPulse did not | Check Settings → Privacy → Excluded apps. Elevated (admin) windows usually still show; if not, run WorkPulse as the same user level. |
| Time seems lower than expected | Idle threshold | Time without keyboard/mouse input beyond the threshold (default 120 s) counts as idle. Raise it in Settings → General if you often read or watch without input. |
| Video/meeting time counted as idle | Same as above | Raise the idle threshold, or pause monitoring during meetings. |
| No reminders appear | Reminders off, app not in the monitored list, focus session active, snoozed, or Windows Focus Assist | Settings → Reminders → **Test reminder**. Leave the monitored-apps list empty to monitor every app. Turn off Windows *Do not disturb* for toasts. |
| Reminders say "suppressed" in reports | One was already on screen | This is by design, so reminders never stack. |
| Websites not detected | Titles disabled, or the browser hides titles | Turn on Settings → Privacy → *Detect website domains*, or install the companion extension for exact domains. |
| Extension says "Token rejected" | Wrong token or port | Copy both again from Settings → Browser extension. A new token requires updating the extension. |
| Extension says "not running" | Bridge off or port in use | Enable the bridge and restart WorkPulse. If the port is busy, change it in both places. |
| Report generation fails | Report file open in Word/Excel, or folder not writable | Close the file, or choose another folder in Settings → Data. See `logs\workpulse.log`. |
| Server registration rejected (403) | Wrong registration code | Ask your administrator for the current `WORKPULSE_REGISTRATION_CODE`. |
| "Server URL must use HTTPS" | Plain http to a remote host | Use https://. Plain http is allowed only for localhost testing. |
| Sync shows TLS / certificate errors | Self-signed certificate | Install the CA on the PC, or (testing only) untick *Verify TLS certificate*. |
| App starts but window doesn't show | Started minimised / already running | Click the tray icon. Launching a second time brings the existing window forward. |
| EXE won't start on another PC | Antivirus quarantine, or only the EXE was copied | Copy the **whole** `dist\WorkPulse` folder and allow it in your antivirus. Check `logs\workpulse.log`. |
| Build_EXE fails | Missing build tools or antivirus locking files | See `logs\build.log`, temporarily exclude the project folder from real-time scanning, and run again. |
| Database corrupted after power loss | Rare SQLite damage | Settings → Data → **Restore from backup** (automatic daily backups are in `backups\`). |
| Restarted after a crash: last minutes missing | Recovery uses the last 5-second heartbeat | At most about 5 seconds are lost. Recovered sessions show `recovered` as their end reason. |
| Want a fresh start | — | Settings → Data → **Delete ALL history** (a safety backup is made first), or delete the `database` folder while WorkPulse is closed. |

**Logs:** `logs\workpulse.log` (app), `logs\setup.log` (setup), `logs\build.log` (EXE build).

**Test suite:** `WorkPulse_Setup.bat` → **[3] Run automated tests**, or `.venv\Scripts\python -m pytest -q tests`.
The tests cover Excel→Chrome switching, background apps, idle, lock/unlock, sleep gaps, midnight splitting, crash
recovery, the 5-minute reminder and its reset, privacy masking, disabled titles, pause, all report formats, backup
and restore, the browser bridge, and a full server sync round-trip.

**Manual Windows checklist:** open Excel, then switch to Chrome; keep several apps open; minimise windows; lock and
unlock (Win+L); stay idle for more than 2 minutes; wait for the 5-minute reminder; end the process in Task Manager
and restart (the session shows as recovered); generate Word and PDF reports; unplug the network (everything still
works); sync to a test server; run the EXE on a PC without Python.
