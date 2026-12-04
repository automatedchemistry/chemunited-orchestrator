; Inno Setup 6 script for the ChemUnited Windows installer.
;
; scripts/build_installer.py stages the files and compiles this script with:
;   ISCC /DAppVersion=<release date> /DFileVersion=<x.y.z> /DStageDir=<stage folder>
;        /DOutputDir=<dist folder> [/DFlowChemSetup=<FlowChem Manager installer>]
;        installer\chemunited.iss
;
; The stage folder holds a private Python (python\) with ChemUnited's packages
; in its site-packages, so users need nothing else installed. With
; FlowChemSetup, the installer can also run FlowChem Manager's own installer.

#ifndef AppVersion
  #error Define AppVersion, the release date, for example ISCC /DAppVersion=2026.12.18
#endif
#ifndef StageDir
  #error Define StageDir, the folder that scripts/build_installer.py stages
#endif
#ifndef FileVersion
  #define FileVersion AppVersion
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
; The longest install folder allowed, so that every installed file still fits in
; Windows' 259-character path limit (see MAX_APP_DIR_LENGTH in the build script).
#ifndef MaxAppDirLength
  #define MaxAppDirLength 110
#endif

#define AppName "ChemUnited"
#define RepoUrl "https://github.com/automatedchemistry/chemunited-orchestrator"
; How the shortcuts start the GUI. -I keeps packages in the user's site-packages
; from shadowing the bundled ones (see PYTHON_FLAGS in chemunited/bundle.py).
#define AppParameters "-I -m chemunited"
; Must match _APP_ID in chemunited/__main__.py, so the taskbar shows the app with
; its shortcut.
#define AppUserModelID "org.chemunited.orchestrator"

#ifdef FlowChemSetup
  ; Inno Setup pads the version in an installer's file info with spaces.
  #define FlowChemVersion Trim(GetStringFileInfo(FlowChemSetup, "ProductVersion"))
  #if FlowChemVersion == ""
    #error Can't read the version of the FlowChem Manager installer in FlowChemSetup
  #endif
#endif

[Setup]
; Never change AppId: upgrades and the uninstaller find the installed copy by it.
AppId={{EF103B44-7AC1-4727-B3FE-6E4AE2CD91E3}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=ChemUnited
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
AppUpdatesURL={#RepoUrl}/releases
VersionInfoVersion={#FileVersion}
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
; "All users" installs into Program Files and needs admin rights. "Just me"
; installs into %LOCALAPPDATA%\Programs and doesn't.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\LICENSE
SetupIconFile=..\packages\chemunited-orchestrator\src\chemunited\shared\resources\icons\chemunited.ico
UninstallDisplayIcon={app}\chemunited.ico
UninstallDisplayName={#AppName}
WizardStyle=modern
; The stage holds several hundred MB: compress in a separate 64-bit process.
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=4
OutputDir={#OutputDir}
OutputBaseFilename=ChemUnited-{#AppVersion}-setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
#ifdef FlowChemSetup
; Hidden when the same or a newer FlowChem Manager is installed: never downgrades.
Name: "flowchemmanager"; Description: "Install FlowChem Manager {#FlowChemVersion} (runs the FlowChem server for your lab devices)"; GroupDescription: "FlowChem:"; Check: OfferFlowChemManager
#endif
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Upgrades start from a clean Python, so packages a newer version dropped don't linger.
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef FlowChemSetup
; Last and in a compression block of its own, so that an unticked task
; decompresses nothing; it is compressed already. Setup deletes {tmp} on exit.
Source: "{#FlowChemSetup}"; DestDir: "{tmp}"; DestName: "FlowChem-Manager-setup.exe"; Tasks: flowchemmanager; Flags: solidbreak nocompression
#endif

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: "{#AppParameters}"; IconFilename: "{app}\chemunited.ico"; Comment: "Design, simulate and run chemical process workflows"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: "{#AppParameters}"; IconFilename: "{app}\chemunited.ico"; Comment: "Design, simulate and run chemical process workflows"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "{#AppParameters}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Also remove what was created after installation, such as bytecode caches.
Type: filesandordirs; Name: "{app}\python"

[Code]
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  // Deeper folders fail halfway through the installation instead.
  if (CurPageID = wpSelectDir) and (Length(WizardDirValue) > {#MaxAppDirLength}) then
  begin
    MsgBox('This folder''s path is too long: Windows couldn''t handle the paths of '
      + 'some ChemUnited files in it. Choose a folder whose path has at most '
      + IntToStr({#MaxAppDirLength}) + ' characters, such as the suggested one.',
      mbError, MB_OK);
    Result := False;
  end;
end;

#ifdef FlowChemSetup
const
  // FlowChem Manager's AppId, from installer/flowchem-manager.iss in flowchem-qt.
  FlowChemKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{A5BF5DE6-26AC-4FA1-AFFE-B21878192ED1}_is1';
  FlowChemReleases = 'https://github.com/automatedchemistry/flowchem-qt/releases';

var
  FlowChemLooked: Boolean;
  // DisplayVersion of the FlowChem Manager installed for all users and for
  // this user, '' where there is none.
  FlowChemAllUsers, FlowChemCurrentUser: String;

function InstalledFlowChem(RootKey: Integer): String;
begin
  if not RegQueryStringValue(RootKey, FlowChemKey, 'DisplayVersion', Result) then
    Result := '';
end;

// The numbers a version starts with: '0.1.0rc1' gives '0.1.0'.
function NumericStart(const Version: String): String;
var
  I: Integer;
begin
  Result := '';
  for I := 1 to Length(Version) do
  begin
    if ((Version[I] < '0') or (Version[I] > '9')) and (Version[I] <> '.') then
      Break;
    Result := Result + Version[I];
  end;
end;

function OlderThanBundled(const Version: String): Boolean;
var
  Installed, Bundled: Int64;
begin
  if not StrToVersion(NumericStart(Version), Installed) then
    Installed := 0;
  if not StrToVersion(NumericStart('{#FlowChemVersion}'), Bundled) then
    Bundled := 0;
  Result := ComparePackedVersion(Installed, Bundled) < 0;
end;

// The task's Check: Setup may call it several times, so it reads the registry once.
function OfferFlowChemManager: Boolean;
begin
  if not FlowChemLooked then
  begin
    FlowChemLooked := True;
    FlowChemAllUsers := InstalledFlowChem(HKLM64);
    FlowChemCurrentUser := InstalledFlowChem(HKCU);
  end;
  Result := ((FlowChemAllUsers = '') or OlderThanBundled(FlowChemAllUsers))
    and ((FlowChemCurrentUser = '') or OlderThanBundled(FlowChemCurrentUser));
end;

procedure InstallFlowChemManager;
var
  Params, LogFile: String;
  ResultCode: Integer;
begin
  if not OfferFlowChemManager then
    Exit;
  LogFile := AddBackslash(GetTempDir) + 'FlowChem-Manager-setup.log';
  Params := '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /LOG="' + LogFile + '"';
  // Upgrade an older copy where it is; otherwise install it as ChemUnited is.
  if (FlowChemAllUsers <> '') or ((FlowChemCurrentUser = '') and IsAdminInstallMode) then
    Params := Params + ' /ALLUSERS'
  else
    Params := Params + ' /CURRENTUSER';
  // FlowChem Manager's installer names its desktop shortcut task the same way.
  if WizardIsTaskSelected('desktopicon') then
    Params := Params + ' /MERGETASKS="desktopicon"';
  WizardForm.StatusLabel.Caption := 'Installing FlowChem Manager {#FlowChemVersion}...';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  try
    if not Exec(ExpandConstant('{tmp}\FlowChem-Manager-setup.exe'), Params, '',
        SW_SHOWNORMAL, ewWaitUntilTerminated, ResultCode) then
      Log('FlowChem Manager''s installer did not start: ' + SysErrorMessage(ResultCode));
  finally
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
  // The installer's exit code, or the Windows error when it did not start.
  if ResultCode <> 0 then
    SuppressibleMsgBox('ChemUnited is installed, but FlowChem Manager could not be '
      + 'installed (code ' + IntToStr(ResultCode) + '). Its log is ' + LogFile
      + '. You can install FlowChem Manager later from ' + FlowChemReleases + '.',
      mbError, MB_OK, IDOK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('flowchemmanager') then
    InstallFlowChemManager;
end;
#endif
