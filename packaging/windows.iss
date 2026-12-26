; Inno Setup script. tools/build_windows.py --packages calls it with the version and the folders.
#ifndef Version
  #error Run this through tools/build_windows.py --packages
#endif
#define Name "Quick Notes"
#define Exe "QuickNotes.exe"
#define Id "{6E0B5C0E-5C2B-4E0B-9B8E-3F1C5B7A2D41}"
#define Page "https://github.com/syaltha0/quick-notes"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
AppId={{#Id}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppPublisher=syaltha0
AppPublisherURL={#Page}
AppSupportURL={#Page}/issues
AppUpdatesURL={#Page}/releases
VersionInfoVersion={#Version}
DefaultDirName={autopf}\{#Name}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
; For the current user by default, without an administrator. All users is offered as a choice.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#Out}
OutputBaseFilename=QuickNotes-Setup
SetupIconFile=..\build\QuickNotes.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Name}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[CustomMessages]
en.Startup=Start {#Name} when I sign in
tr.Startup=Oturum açtığımda {#Name} uygulamasını başlat
en.StillOpen={#Name} is still open. Quit it from its icon next to the clock, then try again.
tr.StillOpen={#Name} hâlâ açık. Saatin yanındaki simgesinden çıkıp yeniden dene.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
; Only asked the first time. Later, the app's own setting decides.
Name: "startup"; Description: "{cm:Startup}"; Check: FirstTime

[InstallDelete]
; Modules of the previous version must not stay behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\{#Exe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "QuickNotes"; ValueData: """{app}\{#Exe}"" --background"; Tasks: startup

[Run]
Filename: "{app}\{#Exe}"; Description: "{cm:LaunchProgram,{#Name}}"; Flags: nowait postinstall skipifsilent runasoriginaluser
Filename: "{app}\{#Exe}"; Parameters: "--background"; Flags: nowait runasoriginaluser; Check: Updating

[Code]
var
  Fresh: Boolean;

function InitializeSetup: Boolean;
begin
  Fresh := not RegKeyExists(HKA, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#Id}_is1');
  Result := True;
end;

function FirstTime: Boolean;
begin
  Result := Fresh;
end;

{ The app passes this when it updates itself. }
function Updating: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then
      Result := True;
end;

function Closed(Path: String): Boolean;
var
  Stream: TFileStream;
begin
  Result := not FileExists(Path);
  if not Result then
    try
      { Windows refuses to open a running program for writing. }
      Stream := TFileStream.Create(Path, fmOpenReadWrite or fmShareExclusive);
      Stream.Free;
      Result := True;
    except
    end;
end;

{ The app has no window to close. Asked this way, it keeps the draft and ends. }
function CloseApp: Boolean;
var
  Path: String;
  Code, I: Integer;
begin
  Path := ExpandConstant('{app}\{#Exe}');
  if not Closed(Path) then
    ExecAsOriginalUser(Path, '--quit', '', SW_HIDE, ewNoWait, Code);
  for I := 1 to 60 do
  begin
    Result := Closed(Path);
    if Result then
      Exit;
    Sleep(250);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if not CloseApp then
    Result := CustomMessage('StillOpen');
end;

function InitializeUninstall: Boolean;
var
  Path: String;
  Code, I: Integer;
begin
  Path := ExpandConstant('{app}\{#Exe}');
  if not Closed(Path) then
    Exec(Path, '--quit', '', SW_HIDE, ewNoWait, Code);
  for I := 1 to 60 do
  begin
    Result := Closed(Path);
    if Result then
      Exit;
    Sleep(250);
  end;
  SuppressibleMsgBox(CustomMessage('StillOpen'), mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Command: String;
begin
  { The app may have written this entry itself, so it is only removed when it starts this copy. }
  if (Step = usPostUninstall) and RegQueryStringValue(HKCU, '{#RunKey}', 'QuickNotes', Command) then
    if Pos(Lowercase(ExpandConstant('{app}\{#Exe}')), Lowercase(Command)) > 0 then
      RegDeleteValue(HKCU, '{#RunKey}', 'QuickNotes');
end;
