@echo off
REM Run this ONCE as Administrator so other PCs on your LAN can open the dashboard.
netsh advfirewall firewall add rule name="Tally Insight 8765" dir=in action=allow protocol=TCP localport=8765 profile=private,domain
pause
