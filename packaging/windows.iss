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

[Files]
Source: "..\dist\Fetchlake Trading Lab\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Fetchlake Trading Lab"; Filename: "{app}\Fetchlake Trading Lab.exe"
Name: "{userdesktop}\Fetchlake Trading Lab"; Filename: "{app}\Fetchlake Trading Lab.exe"

[Run]
Filename: "{app}\Fetchlake Trading Lab.exe"; Description: "Open the Trading Lab now"; Flags: nowait postinstall skipifsilent
; After an update from inside the Lab, open it again.
Filename: "{app}\Fetchlake Trading Lab.exe"; Flags: nowait; Check: IsUpdate

[Code]
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|no}') = 'yes';
end;
