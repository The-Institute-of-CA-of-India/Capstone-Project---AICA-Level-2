"""Run through RESTORE.bat with the dashboard closed."""
from getpass import getpass
from pathlib import Path
from desk import backup

file = input("Drag the .tudbak backup file into this window and press Enter: ").strip().strip('"')
if file and input("This replaces the present data. Type YES to continue: ") == "YES":
    try:
        old = backup.restore(file, getpass("Backup password: "), Path(__file__).resolve().parent / "data")
        print("Restored." + (f" The earlier data is kept in {old.name}." if old else ""))
        print("Run BACKUP.bat to set up backups again.")
    except (backup.BackupError, OSError) as e:
        print(f"Not restored: {e}")
else:
    print("Nothing changed.")
