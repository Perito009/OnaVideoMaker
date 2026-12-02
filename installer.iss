[Setup]
AppName=OnaVideoMaker
AppVersion=1.0.3
DefaultDirName={autopf}\OnaVideoMaker
DefaultGroupName=OnaVideoMaker
OutputDir=dist
OutputBaseFilename=OnaVideoMaker-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "dist\OnaVideoMaker\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\OnaVideoMaker"; Filename: "{app}\OnaVideoMaker.exe"
Name: "{autodesktop}\OnaVideoMaker"; Filename: "{app}\OnaVideoMaker.exe"

[Run]
Filename: "{app}\OnaVideoMaker.exe"; Description: "Lancer OnaVideoMaker"; Flags: postinstall nowait skipifsilent
