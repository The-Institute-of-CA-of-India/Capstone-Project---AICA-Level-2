; OmniBooks - Inno Setup script. Designed & developed by CA Noor (noor36399@gmail.com)
; Builds one Setup file that installs the program for the current user (no admin rights, no Python, no internet).
#define MyAppName "OmniBooks"
#define MyAppVersion "2.0"
#define MyAppPublisher "CA Noor"
#define MyAppExeName "OmniBooks.exe"
#define Root ".."

[Setup]
AppId={{3E7B9C4A-2D61-4F08-9B5E-6C2F1A8D4E07}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppContact=noor36399@gmail.com
AppSupportURL=mailto:noor36399@gmail.com
AppComments=Bookkeeping, VAT and P&L for small businesses - designed & developed by CA Noor
DefaultDirName={localappdata}\Programs\OmniBooks
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir={#Root}\dist\installer
OutputBaseFilename=OmniBooks_Setup_{#MyAppVersion}
SetupIconFile={#Root}\app\static\icons\omnibooks.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=OmniBooksRunning
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#MyAppVersion}.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=OmniBooks Setup
VersionInfoCopyright=Designed & developed by CA Noor (noor36399@gmail.com)

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel2=This will install [name/ver] on your computer.%n%nBookkeeping, Oman VAT return working and Profit & Loss for small businesses - your data stays on this computer.%n%n30-day free trial, then a subscription priced per user.%n%nDesigned & developed by CA Noor (noor36399@gmail.com).
FinishedLabel=OmniBooks is installed.%n%nDesktop icon "OmniBooks" opens your books. Start menu > OmniBooks also has the DEMO company and Uninstall.%n%nFirst login: admin / welcome123 (you will set a new password, then the Setup wizard asks for your company details).

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop icon"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#Root}\dist\OmniBooks\*"; DestDir: "{app}"; Excludes: "data\*,data_demo\*,backups\*,*.log"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Root}\data_demo\demo.db"; DestDir: "{app}\data_demo"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "{#Root}\data_demo\sample_bank_statement.csv"; DestDir: "{app}\data_demo"; Flags: ignoreversion
Source: "{#Root}\data_demo\sample_pos_export.csv"; DestDir: "{app}\data_demo"; Flags: ignoreversion
Source: "{#Root}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\INSTALL.txt"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{app}\data"; Flags: uninsneveruninstall
Name: "{app}\backups"; Flags: uninsneveruninstall

[InstallDelete]
Type: files; Name: "{app}\data_demo\secret.key"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Comment: "OmniBooks - bookkeeping, VAT and P&L"
Name: "{group}\{#MyAppName} DEMO company"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--demo"; WorkingDir: "{app}"; IconFilename: "{app}\_internal\app\static\icons\omnibooks_demo.ico"; Comment: "OmniBooks with sample data (practice / presentation)"
Name: "{group}\How to install and use"; Filename: "{app}\INSTALL.txt"
Name: "{group}\Data and backups folder"; Filename: "{app}"; Comment: "Open the OmniBooks folder"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"; Comment: "Remove OmniBooks (your books are kept)"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon; Comment: "OmniBooks - bookkeeping, VAT and P&L"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Open OmniBooks now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\OmniBooks\window"
Type: filesandordirs; Name: "{localappdata}\OmniBooks\window-demo"
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\data_demo\sample_bank_statement.csv"
Type: files; Name: "{app}\data_demo\sample_pos_export.csv"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    MsgBox('OmniBooks has been removed.' + #13#10 + #13#10 + 'Your books and backups are still in:' + #13#10 +
           ExpandConstant('{app}\data') + #13#10 + ExpandConstant('{app}\backups'), mbInformation, MB_OK);
end;
