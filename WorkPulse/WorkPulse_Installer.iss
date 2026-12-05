; Inno Setup script for WorkPulse (https://jrsoftware.org/isinfo.php)
; 1. Run Build_EXE.bat   2. Open this file in Inno Setup and press Compile (F9)
; Output: installer\WorkPulse_Setup_2.1.0.exe  (per-user install, no admin rights needed)

#define AppName "WorkPulse"
#define AppVersion "2.1.0"

[Setup]
AppId={{6E1B3F0C-7A52-4C1D-9B8E-0F2D5A1C9E77}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=WorkPulse
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=WorkPulse_Setup_{#AppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\WorkPulse.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start WorkPulse when I sign in to Windows"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "dist\WorkPulse\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\WorkPulse.exe"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\WorkPulse.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "WorkPulse"; ValueData: """{app}\WorkPulse.exe"" --minimized"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\WorkPulse.exe"; Description: "Launch WorkPulse now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; user data (database, logs, photos) is kept unless the user deletes the folder manually
