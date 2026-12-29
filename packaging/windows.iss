; Makes the Windows installer. No administrator password needed: it installs for the current person only.
[Setup]
AppId={{6E0B0C0B-6C5B-4F0E-9D0B-7A3B0F1C7200}
AppName=Fetchlake Trading Lab
AppVersion={#Version}
AppPublisher=Fetchlake
DefaultDirName={localappdata}\Programs\Fetchlake Trading Lab
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
LicenseFile=..\trading_lab\static\terms.txt
InfoBeforeFile=before.txt
OutputDir=..\dist
OutputBaseFilename=Fetchlake-Trading-Lab-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=Fetchlake Trading Lab
CloseApplications=force
; The [Run] section opens the Lab again, so Windows mustn't open a second copy.
RestartApplications=no
; Keeps a log in the person's Temp folder, so a failed update can be explained.
SetupLogging=yes

[Files]
Source: "..\dist\Fetchlake Trading Lab\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Fetchlake Trading Lab"; Filename: "{app}\Fetchlake Trading Lab.exe"
Name: "{userdesktop}\Fetchlake Trading Lab"; Filename: "{app}\Fetchlake Trading Lab.exe"

[Run]
Filename: "{app}\Fetchlake Trading Lab.exe"; Description: "Open the Trading Lab now"; Flags: nowait postinstall skipifsilent
; After an update from inside the Lab, open it again.
Filename: "{app}\Fetchlake Trading Lab.exe"; Flags: nowait; Check: IsUpdate; BeforeInstall: WaitBeforeOpening

[Code]
var
  Installed: Boolean;

function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|no}') = 'yes';
end;

{ False while another program, such as a virus scanner or the closing Lab, has the file open. }
function IsFree(const Path: String; Mode: Word): Boolean;
var
  F: TFileStream;
begin
  Result := False;
  try
    F := TFileStream.Create(Path, Mode or fmShareExclusive);
    F.Free;
    Result := True;
  except
  end;
end;

{ The first program file in Folder, or the folders inside it, that isn't free. Empty if all are. }
function FirstBusy(const Folder: String; Mode: Word): String;
var
  R: TFindRec;
  Ext: String;
begin
  Result := '';
  if FindFirst(Folder + '\*', R) then
  try
    repeat
      Ext := Lowercase(ExtractFileExt(R.Name));
      if R.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0 then begin
        if (R.Name <> '.') and (R.Name <> '..') then
          Result := FirstBusy(Folder + '\' + R.Name, Mode);
      end else if ((Ext = '.exe') or (Ext = '.dll') or (Ext = '.pyd')) and (Pos('unins', R.Name) <> 1) then
        if not IsFree(Folder + '\' + R.Name, Mode) then
          Result := Folder + '\' + R.Name;
    until (Result <> '') or not FindNext(R);
  finally
    FindClose(R);
  end;
end;

{ Waits until every program file has been free twice in a row, for up to 45 seconds. Then carries on regardless. }
procedure WaitUntilFree(Mode: Word);
var
  Tries, Clear: Integer;
  Busy: String;
begin
  Clear := 0;
  for Tries := 1 to 90 do begin
    Busy := FirstBusy(ExpandConstant('{app}'), Mode);
    if Busy = '' then
      Clear := Clear + 1
    else begin
      Clear := 0;
      Log('Waiting for ' + Busy);
    end;
    if Clear = 2 then
      Exit;
    Sleep(500);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    WaitUntilFree(fmOpenReadWrite);
  { Runs after the [Run] section, so an update has already opened the Lab by now: don't touch its files. }
  if CurStep = ssPostInstall then begin
    Installed := True;
    if not IsUpdate then
      WaitUntilFree(fmOpenRead);
  end;
end;

{ Virus scanners check new files as they arrive, and the Lab can't start while python312.dll is held. }
procedure WaitBeforeOpening;
begin
  Installed := True;
  WaitUntilFree(fmOpenRead);
  Log('Opening the Lab');
end;

{ An update that couldn't install: open the version they already had. }
procedure DeinitializeSetup;
var
  App: String;
  Code: Integer;
begin
  if IsUpdate and not Installed then begin
    App := ExpandConstant('{localappdata}\Programs\Fetchlake Trading Lab\Fetchlake Trading Lab.exe');
    if FileExists(App) then
      Exec(App, '', '', SW_SHOWNORMAL, ewNoWait, Code);
  end;
end;
