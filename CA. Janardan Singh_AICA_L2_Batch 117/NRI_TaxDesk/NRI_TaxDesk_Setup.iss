; Inno Setup 6 script for NRI TaxDesk.
; First run build_windows.bat (creates dist\NRI_TaxDesk), then compile this script.
; User data lives in %LOCALAPPDATA%\NRI_TaxDesk and is never touched by install or upgrade.

#define AppName "NRI TaxDesk"
#define AppVersion "1.4.0"
#define AppExe "NRI_TaxDesk.exe"

[Setup]
; Keep AppId unchanged in later versions so they upgrade in place.
AppId={{7C0B6E4A-2D5F-4C3A-9E71-5A1D8B3F6C20}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer_output
OutputBaseFilename=NRI_TaxDesk_Setup_{#AppVersion}
SetupIconFile=assets\NRI_TaxDesk.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\NRI_TaxDesk\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\Sample_Data\*"; DestDir: "{app}\Sample_Data"; Flags: recursesubdirs ignoreversion skipifsourcedoesntexist
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "USER_MANUAL.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "TESTING_AND_LIMITATIONS.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Sample test files"; Filename: "{app}\Sample_Data"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\NRI_TaxDesk');
    if DirExists(DataDir) then
      { Default answer is No, including during a silent uninstall. }
      if SuppressibleMsgBox('Also permanently delete your tax database, backups and reports?'
           + #13#10 + DataDir + #13#10#13#10 + 'Choose No to keep them (recommended).',
           mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
