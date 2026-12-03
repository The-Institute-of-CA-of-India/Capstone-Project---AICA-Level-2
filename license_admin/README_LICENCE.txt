LICENCE MANAGER - FOR YOU (THE VENDOR) ONLY
===========================================
Never give this folder, private_key.txt or issued_licences.csv to clients.

ONE-TIME SETUP
  1. Double-click license_manager.bat -> choose 1 (First-time setup).
     Enter your firm name and phone / e-mail (clients see these on the licence screen).
  2. BACK UP license_admin\private_key.txt (e.g. on a pen drive). Without it you cannot
     issue or renew licences for tools you have already distributed.
  3. Run build_exe.bat. The .exe now has a 7-day trial and asks for a licence key afterwards.

ISSUING A LICENCE (each client PC)
  1. The client opens the tool -> licence screen (or Settings -> Licence) shows a Machine ID,
     e.g. 3F2A-91C0-7B44-0D1E. They send it to you.
  2. license_manager.bat -> 2 (Issue / renew): enter the Machine ID, client name, years (1).
  3. Send the key (starts with GST9-) to the client. They paste it and click Activate.

RENEWAL (every year)
  Same as issuing: enter the same Machine ID. The new key is valid for 1 year FROM THE
  CURRENT EXPIRY DATE (early renewal does not lose days). The client pastes the new key in
  Settings -> Licence (or on the licence screen once expired).

A key works only on the PC whose Machine ID it was issued for (use * for any PC).
