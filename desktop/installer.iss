; Programme d'installation Windows de MICROLOGIS Stock Manager (Inno Setup 6)
; Compilé par .github/workflows/windows-desktop.yml après PyInstaller.
; Les données (base, sauvegardes, factures) sont dans %LOCALAPPDATA%\MicrologisStock :
; elles ne sont ni écrasées par une mise à jour ni effacées par la désinstallation.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6C1E2B4A-8F3D-4C55-9B1E-2D7A90E4C3F1}
AppName=MICROLOGIS Stock Manager
AppVersion={#AppVersion}
AppPublisher=MICROLOGIS
DefaultDirName={autopf}\MICROLOGIS Stock Manager
DefaultGroupName=MICROLOGIS Stock Manager
DisableProgramGroupPage=yes
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\build\installer
OutputBaseFilename=MicrologisStock-Setup-{#AppVersion}
SetupIconFile=micrologis.ico
UninstallDisplayIcon={app}\MicrologisStock.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\MicrologisStock\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\MICROLOGIS Stock Manager"; Filename: "{app}\MicrologisStock.exe"
Name: "{group}\Dossier des données MICROLOGIS"; Filename: "{localappdata}\MicrologisStock"
Name: "{autodesktop}\MICROLOGIS Stock Manager"; Filename: "{app}\MicrologisStock.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MicrologisStock.exe"; Description: "{cm:LaunchProgram,MICROLOGIS Stock Manager}"; Flags: nowait postinstall skipifsilent
