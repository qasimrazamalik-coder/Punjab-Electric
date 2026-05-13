#define MyAppName "Punjab Electric"
#define MyAppVersion "1.3.0"
#define MyAppPublisher "Punjab Electric"
#define MyAppExeName "PunjabElectric.exe"

[Setup]
AppId={{5F63236F-31A7-4F5D-8DA7-5D42B8F47E31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\PunjabElectric
DefaultGroupName=Punjab Electric
DisableProgramGroupPage=no
OutputDir=..\release
OutputBaseFilename=PunjabElectric-{#MyAppVersion}-Setup
SetupIconFile=..\resources\punjab-electric.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
ChangesAssociations=no

[Tasks]
Name: "desktopicon"; Description: "Create a Desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\PunjabElectric\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Punjab Electric"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\_internal\resources\punjab-electric.ico"
Name: "{userdesktop}\Punjab Electric"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\_internal\resources\punjab-electric.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Punjab Electric"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
