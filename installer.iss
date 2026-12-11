#ifndef AppSource
#define AppSource "dist\OnaVideoMaker"
#endif

[Setup]
AppName=OnaVideoMaker
AppVersion=1.5.0
DefaultDirName={autopf}\OnaVideoMaker
DefaultGroupName=OnaVideoMaker
OutputDir=dist
OutputBaseFilename=OnaVideoMaker-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\OnaVideoMaker.exe
AppPublisher=OnaVideoMaker
WizardStyle=modern

[Files]
Source: "{#AppSource}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\OnaVideoMaker"; Filename: "{app}\OnaVideoMaker.exe"
Name: "{autodesktop}\OnaVideoMaker"; Filename: "{app}\OnaVideoMaker.exe"

[Run]
Filename: "{app}\OnaVideoMaker.exe"; Description: "Lancer OnaVideoMaker"; Flags: postinstall nowait skipifsilent


