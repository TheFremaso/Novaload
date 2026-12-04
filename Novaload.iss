; ============================================================
;  Novaload - Inno Setup script (Inno Setup 6.x)
;
;  build.bat passes the version from Novaload.py:
;      ISCC /DMyAppVersion=2.1.0 Novaload.iss
;  Compiling this file by hand uses the fallback version below.
; ============================================================

#ifndef MyAppVersion
  #define MyAppVersion "2.1.0"
#endif
#define MyAppName      "Novaload"
#define MyAppPublisher "Fremaso"
#define MyAppURL       "https://github.com/TheFremaso/Novaload"
#define MyAppExeName   "Novaload.exe"
; Must match the mutex name created in Novaload.py
#define MyAppMutex     "NovaloadAppMutex"

[Setup]
; ---- Identity (never change AppId: it's how upgrades find the old install) ----
AppId={{8F3A7C1D-4B92-4A5E-9F1C-2D8E7B3A6F1E}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
AppComments=Download music and videos from YouTube into your library
AppCopyright=Copyright (C) 2026 {#MyAppPublisher}

; ---- Install location ----
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableWelcomePage=no
AllowNoIcons=yes
UsePreviousAppDir=yes
UsePreviousTasks=yes
UsePreviousLanguage=yes

; ---- Running app: ask to close it before installing / uninstalling ----
AppMutex={#MyAppMutex}
CloseApplications=yes
RestartApplications=no

; ---- Uninstaller ----
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}

; ---- Privileges: all users by default, or "only for me" without admin ----
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog

; ---- Requirements ----
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; ---- Output ----
OutputDir=Output
OutputBaseFilename=Novaload-Setup-{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes

; ---- Visuals ----
SetupIconFile=Novaload.ico
WizardImageFile=Novaload-large.bmp
WizardSmallImageFile=Novaload.bmp

; ---- Version info stamped into the installer EXE ----
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCopyright=Copyright (C) 2026 {#MyAppPublisher}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "danish";  MessagesFile: "compiler:Languages\Danish.isl"

[Messages]
english.WelcomeLabel2=This will install {#MyAppName} {#MyAppVersion} on your computer.%n%nNovaload downloads songs, albums and videos from YouTube with proper tags and cover art.%n%nOn first launch it downloads its helper tools (yt-dlp, ffmpeg and Deno), so an internet connection is needed.
danish.WelcomeLabel2=Dette installerer {#MyAppName} {#MyAppVersion} på din computer.%n%nNovaload henter sange, albums og videoer fra YouTube med korrekte tags og coverbilleder.%n%nVed første start henter programmet sine hjælpeværktøjer (yt-dlp, ffmpeg og Deno), så der skal være forbindelse til internettet.

[CustomMessages]
english.DeleteUserData=Do you also want to delete your saved songs (registry), settings and log files?%n%nChoose No to keep them for a future reinstall.
danish.DeleteUserData=Vil du også slette dine gemte sange (registry), indstillinger og logfiler?%n%nVælg Nej for at beholde dem til en senere geninstallation.
english.OpenGitHub=Novaload on GitHub
danish.OpenGitHub=Novaload på GitHub

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Remove files left over by older versions before copying the new ones
Type: filesandordirs; Name: "{app}\_internal"
Type: files;          Name: "{app}\Novaload.bmp"
Type: files;          Name: "{app}\Novaload-large.bmp"

[Files]
; The whole PyInstaller output folder (Novaload.exe + _internal\)
Source: "dist\Novaload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "Novaload.ico";    DestDir: "{app}"; Flags: ignoreversion
; yt-dlp, ffmpeg and Deno are NOT shipped: the app downloads them into
; %APPDATA%\Novaload\bin on first launch and keeps yt-dlp up to date.

[Icons]
Name: "{group}\{#MyAppName}";           Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\Novaload.ico"
Name: "{group}\{cm:OpenGitHub}";        Filename: "{#MyAppURL}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}";     Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\Novaload.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Always remove the downloaded tools (they can be re-downloaded any time)
Type: filesandordirs; Name: "{userappdata}\Novaload\bin"
Type: filesandordirs; Name: "{localappdata}\Novaload"

[Code]
// Ask before deleting the user's own data (registry.json, settings.ini, error.log).
// A silent uninstall keeps it.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\Novaload');
    if DirExists(DataDir) and (not UninstallSilent) then
      if MsgBox(CustomMessage('DeleteUserData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
