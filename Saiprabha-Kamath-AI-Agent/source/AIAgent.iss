[Setup]
AppName=AI Agent
AppVersion=1.0
DefaultDirName={autopf}\AIAgent
DefaultGroupName=AI Agent
OutputDir=C:\AIAgentBuild\installer
OutputBaseFilename=AIAgent-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: "C:\AIAgentBuild\dist\AIAgent\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\AI Agent"; Filename: "{app}\AIAgent.exe"
Name: "{autodesktop}\AI Agent"; Filename: "{app}\AIAgent.exe"

[Run]
Filename: "{app}\AIAgent.exe"; Description: "Start AI Agent"; Flags: nowait postinstall skipifsilent