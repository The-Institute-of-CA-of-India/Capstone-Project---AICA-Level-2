@echo off
title Tally helper - keep this window open
cd /d "%~dp0"
where py >nul 2>nul && (py tally_helper.py) || (python tally_helper.py)
pause
