# Split Mate – Treemap Data Resolution Fix

This revision resolves the selected group by its displayed group name directly against SQLite,
rather than relying on QComboBox currentData/userData. The chart query also explicitly casts
scope IDs to integers and uses a named allocation aggregation.

A status line under the treemap reports participant count, allocation record count, expense count
and total allocated share. If no allocations are returned, it distinguishes missing expenses
from missing allocation records.

The uploaded database was inspected separately: National Holidays (scope ID 2) has five expenses,
35 allocation records and OMR 58.600 allocated across ten participants.

## Run
Extract the ZIP and run `install_and_run.bat` from the `SplitMate_Modern` folder.

Back up `%APPDATA%\SplitMate\splitmate.db` before upgrading.


## Dashboard layout adjustment
The treemap now occupies a bounded chart area. The allocation status and interaction hint are placed in a separate footer beneath the chart, preventing text from overlapping the coloured tiles.


## Split Mate application icon
- `assets/splitmate.ico` contains 16, 24, 32, 48, 64, 128 and 256 pixel icon sizes.
- `assets/splitmate_icon.png` is the high-resolution PNG source.
- The icon is applied to the application window and packaged EXE.
- `build_exe.bat` passes the icon to PyInstaller and bundles the ICO asset.
- Keep the `assets` folder beside `main.py` when running from source.
