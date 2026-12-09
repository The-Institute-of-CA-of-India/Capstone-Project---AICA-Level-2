; Inno Setup script for Jewellery Invoice Maker App
; 1) Build the EXE first:
;      pyinstaller --noconfirm --onedir --windowed --name JewelleryInvoiceMaker jewellery_invoice_maker.py   (or just run build_windows.bat)
;    (result: the folder dist\JewelleryInvoiceMaker\ containing JewelleryInvoiceMaker.exe)
; 2) Put this .iss next to the "dist" folder and compile it with Inno Setup.
;
; The app stores its data in \database, \invoices_pdf and \backup INSIDE the install folder
; (next to the EXE). Those folders are created here with "users-modify" rights so that normal
; (non-admin) Windows users can write to them even when installed under C:\Program Files.
; Uninstalling never deletes customer data (Inno only removes files it installed).

#define MyAppName "Jewellery Invoice Maker App"
#define MyAppVersion "3.0.0"
#define MyAppExe "JewelleryInvoiceMaker.exe"

[Setup]
AppId={{8F3B2C71-5A4D-4E0B-9C61-5B1A7E0D2C44}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\JewelleryInvoiceMaker
DefaultGroupName={#MyAppName}
OutputBaseFilename=JewelleryInvoiceMaker_Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
UninstallDisplayIcon={app}\{#MyAppExe}
WizardStyle=modern

[Dirs]
Name: "{app}";              Permissions: users-modify
Name: "{app}\database";     Permissions: users-modify
Name: "{app}\invoices_pdf"; Permissions: users-modify
Name: "{app}\backup";       Permissions: users-modify
Name: "{app}\exports";      Permissions: users-modify

[Files]
Source: "dist\JewelleryInvoiceMaker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent
