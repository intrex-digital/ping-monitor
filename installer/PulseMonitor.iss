; PulseMonitor installer.
;
; Build with:  iscc installer\PulseMonitor.iss   (from the repository root)
; Requires Inno Setup 6 and an output folder from installer\scripts\build-app.ps1, plus the
; PostgreSQL binaries under installer\pgsql and WinSW under installer\services\bin.
;
; What it does, in order:
;   1. On a new installation, asks for the first administrator's username and password. On an
;      upgrade, asks for the password while preserving the existing administrator username.
;   2. On an upgrade, takes a database backup before replacing any files.
;   3. Installs the application and PostgreSQL, creates the database with a generated password and
;      stores the connection string under DPAPI.
;   4. Sets the administrator password, registers the service, opens the firewall and adds the
;      shortcuts.
;   5. On uninstall, removes the service and asks whether to keep the data.

#define AppName "PulseMonitor"
#define AppVersion "2.0.20"
#define AppPublisher "PulseMonitor"
#define ServiceName "PulseMonitor"

[Setup]
AppId={{8F3C2B10-7D64-4E2A-9B71-5C6E1A0D4F22}
AppName={#AppName}
AppVersion={#AppVersion}
VersionInfoVersion=2.0.20.0
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
MinVersion=10.0
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=PulseMonitor-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; The service and the firewall rule need an administrator.
PrivilegesRequired=admin
UninstallDisplayName={#AppName}
CloseApplications=yes
; The program, PostgreSQL and a week of results. Inno checks it before copying a file.
ExtraDiskSpaceRequired=419430400

[Files]
Source: "output\PulseMonitor\*"; DestDir: "{app}\PulseMonitor"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "pgsql\*"; DestDir: "{app}\PostgreSQL"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "services\bin\WinSW-x64.exe"; DestDir: "{app}"; DestName: "PulseMonitorService.exe"
Source: "services\PulseMonitor.xml"; DestDir: "{app}"; DestName: "PulseMonitorService.xml"
Source: "scripts\test-port.ps1"; DestDir: "{tmp}"; Flags: dontcopy
Source: "scripts\test-address.ps1"; DestDir: "{tmp}"; Flags: dontcopy
Source: "scripts\stop-services.ps1"; DestDir: "{tmp}"; Flags: dontcopy
Source: "scripts\migrate-legacy-install.ps1"; DestDir: "{tmp}"; Flags: dontcopy
Source: "scripts\init-database.ps1"; DestDir: "{tmp}"; Flags: dontcopy
Source: "scripts\install-service.ps1"; DestDir: "{tmp}"; Flags: dontcopy
Source: "scripts\uninstall-service.ps1"; DestDir: "{app}"
; PostgreSQL will not start without the Microsoft Visual C++ runtime. It ships inside the setup and
; is installed only when it is missing, before a single file is copied.
Source: "redist\vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: dontcopy

[Icons]
Name: "{group}\PulseMonitor"; Filename: "https://localhost:{code:GetPort}/"
Name: "{group}\Uninstall PulseMonitor"; Filename: "{uninstallexe}"
Name: "{commondesktop}\PulseMonitor"; Filename: "https://localhost:{code:GetPort}/"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Run]
Filename: "https://localhost:{code:GetPort}/"; Description: "Open the dashboard"; Flags: postinstall shellexec nowait

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\uninstall-service.ps1"" -InstallRoot ""{app}"""; Flags: runhidden waituntilterminated; RunOnceId: "StopPulseMonitorService"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\PingMonitor"

[Code]
var
  AddressPage: TInputQueryWizardPage;
  PortPage: TInputQueryWizardPage;
  AccountPage: TInputQueryWizardPage;
  PasswordPage: TInputQueryWizardPage;
  ExistingInstallation: Boolean;
  KeepData: Boolean;

function ParamOr(ArgName: String; DefaultValue: String): String;
var
  Supplied: String;
begin
  (* {param:ARG|default} is the documented way to read a /ARG=value setup argument. The sentinel
     distinguishes "not supplied" from "supplied with the same text as the default". *)
  Supplied := ExpandConstant('{param:' + ArgName + '|__missing__}');
  if Supplied = '__missing__' then
    Result := DefaultValue
  else
    Result := Supplied;
end;

function ChosenAddress: String;
begin
  Result := Trim(ParamOr('ADDRESS', AddressPage.Values[0]));
end;

function ChosenPort: String;
begin
  Result := Trim(ParamOr('PORT', PortPage.Values[0]));
end;

function ChosenUsername: String;
begin
  if ExistingInstallation then
    Result := 'admin'
  else
    Result := Trim(ParamOr('USERNAME', AccountPage.Values[0]));
end;

{ The password may come from a file for an unattended install, so it never sits on a command line. }
function ChosenPassword: String;
var
  FileName: String;
  Lines: TArrayOfString;
begin
  FileName := Trim(ParamOr('PASSFILE', ''));
  if (FileName <> '') and FileExists(FileName) then
  begin
    if LoadStringsFromFile(FileName, Lines) and (GetArrayLength(Lines) > 0) then
      Result := Trim(Lines[0])
    else
      Result := '';
  end
  else if ExistingInstallation then
    Result := PasswordPage.Values[0]
  else
    Result := AccountPage.Values[1];
end;

function HasExistingInstallation: Boolean;
var
  InstallDir: String;
begin
  InstallDir := WizardDirValue;
  Result :=
    FileExists(ExpandConstant('{commonappdata}\PulseMonitor\pgdata\PG_VERSION')) or
    FileExists(ExpandConstant('{commonappdata}\PingMonitor\pgdata\PG_VERSION')) or
    FileExists(InstallDir + '\PulseMonitor\PulseMonitor.exe') or
    FileExists(InstallDir + '\PingMonitor\PingMonitor.exe');
end;

function IsValidUsername(Value: String): Boolean;
var
  I: Integer;
begin
  Result := (Length(Value) >= 3) and (Length(Value) <= 100);
  if not Result then
    Exit;

  { The username is passed as a quoted process argument; reject characters that can break quoting. }
  Result := (Pos('"', Value) = 0) and (Pos('\', Value) = 0);
  for I := 1 to Length(Value) do
    if Ord(Value[I]) < 32 then
      Result := False;
end;

function GetPort(Param: String): String;
begin
  Result := ChosenPort;
end;

function GetAddress(Param: String): String;
begin
  Result := ChosenAddress;
end;

{ Pascal Script has no NewLine constant, and a line may not begin with #13#10 because the
  preprocessor would read it as a directive. }
function LineBreak: String;
begin
  Result := #13#10;
end;

{ Returns the last lines of a log file, so a failure can be explained on screen. }
function LogTail(FileName: String; Lines: Integer): String;
var
  Data: TArrayOfString;
  I, First: Integer;
begin
  Result := '';
  if not FileExists(FileName) then
  begin
    Result := '(no log file was written)';
    Exit;
  end;

  if not LoadStringsFromFile(FileName, Data) then
  begin
    Result := '(the log file could not be read)';
    Exit;
  end;

  First := GetArrayLength(Data) - Lines;
  if First < 0 then
    First := 0;

  for I := First to GetArrayLength(Data) - 1 do
    Result := Result + Data[I] + #13#10;
end;

{ Runs a PowerShell script and returns its exit code. }
{ Runs a PowerShell script and returns its exit code. Standard output and errors are captured to a
  file next to the service logs, so a failure can be explained in the dialog instead of being lost
  with the hidden console. }
function RunPowerShell(ScriptFile, Arguments: String; var Code: Integer): Boolean;
var
  Command, LogPath: String;
begin
  LogPath := ExpandConstant('{commonappdata}\PulseMonitor\logs\') +
    ExtractFileName(ScriptFile) + '.output.log';
  ForceDirectories(ExpandConstant('{commonappdata}\PulseMonitor\logs'));

  Command := '/c ""powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "' + ScriptFile +
    '" ' + Arguments + ' 1> "' + LogPath + '" 2>&1"';
  Result := Exec(ExpandConstant('{sys}\cmd.exe'), Command, '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure InitializeWizard;
begin
  ExistingInstallation := HasExistingInstallation;

  AddressPage := CreateInputQueryPage(wpSelectProgramGroup,
    'Dashboard address', 'Which network address should the dashboard listen on?',
    'Leave 0.0.0.0 to allow this machine and the local network to reach it. Use 127.0.0.1 to keep the dashboard on this computer only.');
  AddressPage.Add('Address:', False);
  AddressPage.Values[0] := '0.0.0.0';

  PortPage := CreateInputQueryPage(AddressPage.ID,
    'Web port', 'Which port should the dashboard use?',
    'The default is 59698. The port must be free, except when held by the PulseMonitor installation being upgraded.');
  PortPage.Add('Port:', False);
  PortPage.Values[0] := '59698';

  if ExistingInstallation then
  begin
    PasswordPage := CreateInputQueryPage(PortPage.ID,
      'Administrator password', 'Choose the password for the existing administrator account',
      'The password must be at least 12 characters. The existing administrator username is preserved.');
    PasswordPage.Add('Password:', True);
    PasswordPage.Add('Confirm password:', True);
  end
  else
  begin
    AccountPage := CreateInputQueryPage(PortPage.ID,
      'Administrator account', 'Create the first administrator account',
      'Choose a username and a password of at least 12 characters. Keep both: they are required to sign in.');
    AccountPage.Add('Username:', False);
    AccountPage.Values[0] := 'admin';
    AccountPage.Add('Password:', True);
    AccountPage.Add('Confirm password:', True);
  end;
end;

{ The port check runs while the wizard is open, so a poor choice is caught before anything is
  installed. }
function NextButtonClick(CurPageID: Integer): Boolean;
var
  Port: Integer;
  Code: Integer;
  Script: String;
begin
  Result := True;

  if CurPageID = AddressPage.ID then
  begin
    if ChosenAddress = '' then
    begin
      MsgBox('Enter an address, or 0.0.0.0 to listen everywhere.', mbError, MB_OK);
      Result := False;
      Exit;
    end;

    ExtractTemporaryFile('test-address.ps1');
    Script := ExpandConstant('{tmp}\test-address.ps1');
    if RunPowerShell(Script, '-Address "' + ChosenAddress + '"', Code) and (Code <> 0) then
    begin
      if Code = 1 then
        MsgBox('That is not an IPv4 address. Enter an address such as 192.168.1.20, 127.0.0.1 or 0.0.0.0.', mbError, MB_OK)
      else
        MsgBox('This machine does not have the address ' + ChosenAddress + '. Enter one of its own addresses, 127.0.0.1, or 0.0.0.0.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
  end
  else if CurPageID = PortPage.ID then
  begin
    Port := StrToIntDef(ChosenPort, 0);
    if (Port < 1) or (Port > 65535) then
    begin
      MsgBox('Enter a port between 1 and 65535.', mbError, MB_OK);
      Result := False;
      Exit;
    end;

    { Allow only the listener owned by the existing product; another process on the chosen port is
      still a conflict, even during an upgrade. }
    ExtractTemporaryFile('test-port.ps1');
    Script := ExpandConstant('{tmp}\test-port.ps1');
    if not RunPowerShell(Script,
        '-Port ' + IntToStr(Port) + ' -AllowedExecutables "' +
          ExpandConstant('{app}\PulseMonitor\PulseMonitor.exe') + '|' +
          ExpandConstant('{app}\PingMonitor\PingMonitor.exe') + '|' +
          ExpandConstant('{app}\PulseMonitorService.exe') + '|' +
          ExpandConstant('{app}\PingMonitorService.exe') + '"',
        Code) then
    begin
      MsgBox('Setup could not verify whether port ' + IntToStr(Port) + ' is available.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    if Code <> 0 then
    begin
      MsgBox('Port ' + IntToStr(Port) + ' is already in use by another process. Choose another one.', mbError, MB_OK);
      Result := False;
    end;
  end
  else if (ExistingInstallation and (CurPageID = PasswordPage.ID)) or
      ((not ExistingInstallation) and (CurPageID = AccountPage.ID)) then
  begin
    if (not ExistingInstallation) and not IsValidUsername(ChosenUsername) then
    begin
      MsgBox('Enter a username of 3 to 100 characters. Quotes, backslashes and control characters are not allowed.', mbError, MB_OK);
      Result := False;
      Exit;
    end;

    { An unattended install supplies the password in a file, so there is no second field to compare. }
    if Length(ChosenPassword) < 12 then
    begin
      MsgBox('The password must be at least 12 characters.', mbError, MB_OK);
      Result := False;
    end
    else if Trim(ParamOr('PASSFILE', '')) = '' then
    begin
      if ExistingInstallation then
      begin
        if ChosenPassword <> PasswordPage.Values[1] then
        begin
          MsgBox('The two passwords do not match.', mbError, MB_OK);
          Result := False;
        end;
      end
      else if ChosenPassword <> AccountPage.Values[2] then
      begin
        MsgBox('The two passwords do not match.', mbError, MB_OK);
        Result := False;
      end;
    end;
  end;
end;

{ PostgreSQL is built against the Microsoft Visual C++ runtime, and a machine that has never had a
  Visual C++ application cannot start it. Windows 10 and 11 usually have it; a clean virtual machine
  often does not, which is why it is bundled rather than assumed. }
function VcRuntimeMissing: Boolean;
var
  System32: String;
begin
  System32 := ExpandConstant('{sys}\');
  Result :=
    (not FileExists(System32 + 'vcruntime140.dll')) or
    (not FileExists(System32 + 'vcruntime140_1.dll')) or
    (not FileExists(System32 + 'msvcp140.dll'));
end;

{ Returns an empty string on success, or the reason the runtime could not be installed. }
function InstallVcRuntime: String;
var
  Code: Integer;
  Redist: String;
begin
  Result := '';

  if not VcRuntimeMissing then
    Exit;

  ExtractTemporaryFile('vc_redist.x64.exe');
  Redist := ExpandConstant('{tmp}\vc_redist.x64.exe');

  WizardForm.StatusLabel.Caption := 'Installing the Microsoft Visual C++ runtime...';

  if not Exec(Redist, '/install /quiet /norestart', '', SW_HIDE, ewWaitUntilTerminated, Code) then
  begin
    Result := 'The Microsoft Visual C++ runtime could not be started.';
    Exit;
  end;

  { 0 installed, 3010 installed and a restart is pending, 1638 a newer version is already present. }
  if (Code <> 0) and (Code <> 3010) and (Code <> 1638) then
    Result := 'The Microsoft Visual C++ runtime could not be installed (code ' + IntToStr(Code) +
      '). PostgreSQL cannot start without it.';
end;

{ Removes the services a failed install left behind, so the machine is not left with a service
  pointing at files that the rollback is about to delete. }
procedure RemovePartialInstall;
var
  Code: Integer;
  Script: String;
begin
  Script := ExpandConstant('{app}\uninstall-service.ps1');
  if FileExists(Script) then
    RunPowerShell(Script, '-InstallRoot "' + ExpandConstant('{app}') + '"', Code);
end;

{ Stops the install with an explanation and takes the partial install with it. }
procedure AbortInstall(Message: String);
begin
  RemovePartialInstall;
  RaiseException(Message);
end;

{ Upgrade path: if this is an upgrade, stop the services, dump the database, and only then let the
  installer replace files. A failure here leaves the machine exactly as it was. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  DataRoot, Backup, PgDump, AppExe, LegacyAppExe, LegacyPgData, NewPgData, Script, Detail: String;
begin
  Result := '';

  { Checked before anything is copied, so a machine that cannot run PostgreSQL is caught while the
    install can still stop cleanly. }
  Result := InstallVcRuntime;
  if Result <> '' then
    Exit;

  DataRoot := ExpandConstant('{commonappdata}\{#AppName}');
  AppExe := ExpandConstant('{app}\PulseMonitor\PulseMonitor.exe');
  LegacyAppExe := ExpandConstant('{app}\PingMonitor\PingMonitor.exe');
  LegacyPgData := ExpandConstant('{commonappdata}\PingMonitor\pgdata\PG_VERSION');
  NewPgData := ExpandConstant('{commonappdata}\PulseMonitor\pgdata\PG_VERSION');
  PgDump := ExpandConstant('{app}\PostgreSQL\bin\pg_dump.exe');

  { A failed earlier 2.0 install may already have copied the new executable without migrating the
    legacy database. Prefer the old binary until the cluster itself has been migrated. }
  if FileExists(LegacyAppExe) and FileExists(LegacyPgData) and not FileExists(NewPgData) then
  begin
    AppExe := LegacyAppExe;
    DataRoot := ExpandConstant('{commonappdata}\PingMonitor');
  end
  else if not FileExists(AppExe) and FileExists(LegacyAppExe) then
  begin
    AppExe := LegacyAppExe;
    DataRoot := ExpandConstant('{commonappdata}\PingMonitor');
  end;

  if FileExists(LegacyPgData) and not FileExists(AppExe) then
  begin
    Result := 'A PingMonitor database exists, but its application executable was not found, so Setup cannot create the required pre-upgrade backup.';
    Exit;
  end;

  if FileExists(AppExe) then
  begin
    ForceDirectories(DataRoot + '\backup');
    Backup := DataRoot + '\backup\before-upgrade-' +
      GetDateTimeString('yyyymmdd-hhnnss', '-', ':') + '.dump';

    if not FileExists(PgDump) then
    begin
      Result := 'The application is installed but its pg_dump was not found, so the database could not be backed up. Nothing was changed.';
      Exit;
    end;

    { The application owns the connection string and its password, so it takes the dump; the password
      is passed to pg_dump through the child process environment, never on a command line. }
    if not Exec(AppExe,
        '--backup-database --pg-dump "' + PgDump + '" --output "' + Backup + '"',
        '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
    begin
      Result := 'The backup before upgrading failed, so nothing was changed.';
      Exit;
    end;
  end;

  { A running service cannot be replaced, and stopping it after the file copy is too late. }
  ExtractTemporaryFile('stop-services.ps1');
  Script := ExpandConstant('{tmp}\stop-services.ps1');
  if not RunPowerShell(Script, '', Code) or (Code <> 0) then
  begin
    Detail := LogTail(DataRoot + '\logs\service.log', 10);
    Result := 'The running services could not be stopped, so nothing was changed.' +
      LineBreak + LineBreak + Detail;
    Exit;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  PortNumber: Integer;
  Script, PasswordFile, AdminFile, Detail, LogPath: String;
begin
  if CurStep <> ssPostInstall then
    Exit;

  { An unattended install skips the wizard pages, so the same checks the pages make are repeated
    here. The values come from /ADDRESS, /PORT and /PASSFILE when supplied. }
  PortNumber := StrToIntDef(ChosenPort, 0);
  if (PortNumber < 1) or (PortNumber > 65535) then
    AbortInstall('The port must be between 1 and 65535.');
  if ChosenAddress = '' then
    AbortInstall('Enter the address to listen on, or 0.0.0.0.');
  if not IsValidUsername(ChosenUsername) then
    AbortInstall('Enter a username of 3 to 100 characters without quotes, backslashes or control characters.');
  if Length(ChosenPassword) < 12 then
    AbortInstall('The administrator password must be at least 12 characters.');

  ExtractTemporaryFile('test-address.ps1');
  Script := ExpandConstant('{tmp}\test-address.ps1');
  if not RunPowerShell(Script, '-Address "' + ChosenAddress + '"', Code) or (Code <> 0) then
    AbortInstall('The address ' + ChosenAddress +
      ' cannot be used on this machine. Enter one of its own IPv4 addresses, 127.0.0.1, or 0.0.0.0.');

  { The rebrand kept the Inno AppId, so upgrades reuse the PingMonitor install directory. Retire
    the old service names after files are copied, but before PostgreSQL registers the new service. }
  ExtractTemporaryFile('migrate-legacy-install.ps1');
  Script := ExpandConstant('{tmp}\migrate-legacy-install.ps1');
  if not RunPowerShell(Script,
      '-InstallRoot "' + ExpandConstant('{app}') + '"', Code) or (Code <> 0) then
    AbortInstall('The previous PingMonitor services could not be removed. Setup stopped before starting PulseMonitor.');

  { The database: initdb, the role and database, and the protected connection string. }
  ExtractTemporaryFile('init-database.ps1');
  Script := ExpandConstant('{tmp}\init-database.ps1');
  if not RunPowerShell(Script,
      '-BinDir "' + ExpandConstant('{app}\PostgreSQL\bin') + '"', Code) or (Code <> 0) then
  begin
    { Built up first: a continuation line may not begin with #, which is how Pascal writes
      character codes, because the preprocessor would read it as a directive. }
    LogPath := ExpandConstant('{commonappdata}') + '\PulseMonitor\logs\init-database.ps1.output.log';
    Detail := LogTail(LogPath, 18);
    if Detail = '(no log file was written)' then
      Detail := LogTail(ExpandConstant('{commonappdata}') + '\PulseMonitor\logs\init-database.log', 18);
    MsgBox('The database could not be created, so monitoring will not work.' + LineBreak + LineBreak +
      Detail + LineBreak + LineBreak +
      'Full log: ' + LogPath,
      mbError, MB_OK);
    AbortInstall('Setup stopped because the database step failed.');
  end;

  { The username is not secret; the administrator password goes through a temporary file, never a
    command line that could end up in a log. }
  AdminFile := ExpandConstant('{tmp}\admin-password.txt');
  PasswordFile := ExpandConstant('{app}\PulseMonitor\PulseMonitor.exe');
  SaveStringToFile(AdminFile, ChosenPassword, False);
  if not Exec(PasswordFile,
      '--set-admin-password --username "' + ChosenUsername +
      '" --password-file "' + AdminFile + '"',
      '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
  begin
    DeleteFile(AdminFile);
    MsgBox('Setting the administrator password failed, so setup stopped.', mbError, MB_OK);
    AbortInstall('Setup stopped because the administrator password could not be set.');
  end;
  DeleteFile(AdminFile);

  { The service, the firewall rule and the shortcuts. The shortcuts are created by [Icons] above, so
    the script is told not to create a second one. }
  ExtractTemporaryFile('install-service.ps1');
  Script := ExpandConstant('{tmp}\install-service.ps1');
  if not RunPowerShell(Script,
      '-InstallRoot "' + ExpandConstant('{app}') + '" -Port ' + ChosenPort +
      ' -HostAddress "' + ChosenAddress + '" -SkipShortcut',
      Code) or (Code <> 0) then
  begin
    { Prefer the installer script output when available, falling back to WinSW logs. }
    LogPath := ExpandConstant('{commonappdata}') + '\PulseMonitor\logs\install-service.ps1.output.log';
    Detail := LogTail(LogPath, 18);
    if (Detail = '(no log file was written)') or (Detail = '(the log file could not be read)') then
    begin
      LogPath := ExpandConstant('{commonappdata}') + '\PulseMonitor\logs\PulseMonitorService.err.log';
      Detail := LogTail(LogPath, 18);
    end;
    if (Detail = '(no log file was written)') or (Detail = '(the log file could not be read)') then
    begin
      LogPath := ExpandConstant('{commonappdata}') + '\PulseMonitor\logs\PulseMonitorService.wrapper.log';
      Detail := LogTail(LogPath, 18);
    end;
    MsgBox('The service could not be installed, so monitoring will not start.' + LineBreak + LineBreak +
      Detail + LineBreak + LineBreak +
      'Full log: ' + LogPath,
      mbError, MB_OK);
    AbortInstall('Setup stopped because the service could not be installed.');
  end;
end;

{ Uninstall: removing the service is mandatory, deleting the data is not. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
  DataRoot, Script: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    { Both services are removed here: the database service is not much use without the application,
      and leaving it registered would keep a port open after the program is gone. }
    Script := ExpandConstant('{app}\uninstall-service.ps1');
    if FileExists(Script) then
      RunPowerShell(Script, '-InstallRoot "' + ExpandConstant('{app}') + '"', Code)
    else
      MsgBox('The uninstaller script was not found, so the services may still be registered. ' +
        'Remove the PulseMonitor and PulseMonitorDatabase services manually.', mbError, MB_OK);
  end
  else if CurUninstallStep = usPostUninstall then
  begin
    DataRoot := ExpandConstant('{commonappdata}\{#AppName}');
    { Only an explicit No deletes the history. Closing the dialog, or a silent uninstall, keeps it:
      losing a year of monitoring data because a dialog was dismissed is not acceptable. }
    KeepData := MsgBox('Keep the monitoring history and settings?' + #13#10 + #13#10 +
      'Choose Yes to keep them, so a later install finds the data. Choose No to delete everything.',
      mbConfirmation, MB_YESNO) <> IDNO;

    if not KeepData then
    begin
      DelTree(DataRoot, True, True, True);
      DelTree(ExpandConstant('{commonappdata}\PingMonitor'), True, True, True);
    end;
  end;
end;
