; Compiled by release/windows/build.ps1. Paths below are relative to the repository root.
#ifndef AppVer
  #error AppVer must be supplied by build.ps1
#endif
#ifdef TestInstall
  #define ProductId "SwiftClick.InstallerTest"
  #define ProductName "Swift Click Installer Test"
  #define OutputName "SwiftClick-" + AppVer + "-InstallerTest"
#else
  #define ProductId "SwiftClick.Desktop"
  #define ProductName "Swift Click"
  #define OutputName "SwiftClick-" + AppVer + "-Setup"
#endif

[Setup]
SourceDir=..\..
AppId={#ProductId}
AppName={#ProductName}
AppVersion={#AppVer}
AppVerName={#ProductName} {#AppVer}
AppPublisher=benoitzelsmann
AppPublisherURL=https://swiftclick.org/
AppSupportURL=https://github.com/benoitzelsmann/swift-click/issues
AppUpdatesURL=https://github.com/benoitzelsmann/swift-click/releases/latest
VersionInfoDescription={#ProductName} installer
VersionInfoProductName={#ProductName}
VersionInfoVersion={#AppVer}
DefaultDirName={localappdata}\Programs\{#ProductName}
PrivilegesRequired=lowest
UsePreviousAppDir=yes
UsePreviousTasks=yes
#ifdef PublicBuild
SignTool=swiftclick
SignedUninstaller=yes
#endif
; Windows 10 22H2 (19045) and Windows 11. Qt 6.12, Python 3.12, WinRT Bluetooth
; and the Win32/UI Automation calls used here are all available from Windows 10 1809.
MinVersion=10.0.19045
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
AllowNetworkDrive=no
AllowUNCPath=no
AllowRootDirectory=no
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\SwiftClick.exe
UninstallDisplayName={#ProductName}
WizardStyle=modern
WizardSizePercent=110
DisableWelcomePage=no
SetupIconFile=swift_click\resources\assets\app.ico
OutputDir=dist
OutputBaseFilename={#OutputName}
Compression=lzma2/fast
SolidCompression=yes
SetupMutex={#ProductId}.Setup
CloseApplications=yes
CloseApplicationsFilter=SwiftClick.exe,*.dll,*.pyd
RestartApplications=no
ChangesAssociations=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
en.CloseSwiftClick=Close Swift Click and wait for the controller to finish disconnecting, then try again.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "docs\PRIVACY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "docs\INSTALLATION.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "dist\notices\*"; DestDir: "{app}\notices"; Flags: ignoreversion recursesubdirs
Source: "dist\SwiftClick\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

Source: "swift_click\resources\assets\app.ico"; DestDir: "{app}"; DestName: "swift-click-control.ico"; Flags: ignoreversion

[InstallDelete]
; This directory contains only our frozen runtime. Replace it rather than
; accumulating obsolete libraries across upgrades. User data lives elsewhere.
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\SwiftClickBridge.exe"
Type: files; Name: "{app}\app.swiftclick.bridge.json"
Type: files; Name: "{app}\browser-release.json"
Type: filesandordirs; Name: "{app}\edge-youtube"

[Registry]
#ifndef TestInstall
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\app.swiftclick.bridge"; Flags: deletekey
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\app.swiftclick.bridge"; Flags: deletekey
Root: HKLM; Subkey: "Software\Google\Chrome\NativeMessagingHosts\app.swiftclick.bridge"; Flags: deletekey; Check: IsAdminInstallMode
Root: HKLM; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\app.swiftclick.bridge"; Flags: deletekey; Check: IsAdminInstallMode
#endif

[Icons]
Name: "{autoprograms}\{#ProductName}"; Filename: "{app}\SwiftClick.exe"; WorkingDir: "{app}"; IconFilename: "{app}\swift-click-control.ico"; AppUserModelID: "{#ProductId}"
Name: "{autodesktop}\{#ProductName}"; Filename: "{app}\SwiftClick.exe"; WorkingDir: "{app}"; IconFilename: "{app}\swift-click-control.ico"; AppUserModelID: "{#ProductId}"; Tasks: desktopicon

[Run]
Filename: "{app}\SwiftClick.exe"; Description: "{cm:LaunchProgram,Swift Click}"; Flags: nowait postinstall skipifsilent

[Code]
function FindWindowEx(Parent, After: HWND; ClassName, WindowName: LongWord): HWND;
  external 'FindWindowExW@user32.dll stdcall';
function GetWindowText(Wnd: HWND; Text: String; Count: Integer): Integer;
  external 'GetWindowTextW@user32.dll stdcall';
function GetWindowThreadProcessId(Wnd: HWND; var ProcessId: LongWord): LongWord;
  external 'GetWindowThreadProcessId@user32.dll stdcall';
function OpenProcess(Access: LongWord; Inherit: Boolean; ProcessId: LongWord): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function QueryFullProcessImageName(Process: THandle; Flags: LongWord;
  Filename: String; var Size: LongWord): Boolean;
  external 'QueryFullProcessImageNameW@kernel32.dll stdcall';
function WaitForSingleObject(Handle: THandle; Milliseconds: LongWord): LongWord;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function CloseInstalledApplication(): Boolean;
var
  Wnd: HWND;
  ProcessId, Size, Attempt: LongWord;
  Process: THandle;
  Filename, WindowTitle: String;
begin
  Result := True;
  Wnd := 0;
  Process := 0;
  { Multiple development/test copies can have the same title. Match the path. }
  while True do begin
    Wnd := FindWindowEx(0, Wnd, 0, 0);
    if Wnd = 0 then exit;
    WindowTitle := StringOfChar(#0, 512);
    SetLength(WindowTitle, GetWindowText(Wnd, WindowTitle, 512));
    { With the space: the main window is named "Swift Click 5.0.0", the capture badge only "Swift Click". }
    if Pos('Swift Click ', WindowTitle) <> 1 then continue;
    GetWindowThreadProcessId(Wnd, ProcessId);
    Process := OpenProcess($00101000, False, ProcessId);
    if Process <> 0 then begin
      Filename := StringOfChar(#0, 32768);
      Size := Length(Filename);
      if QueryFullProcessImageName(Process, 0, Filename, Size) then begin
        SetLength(Filename, Size);
        if CompareText(Filename, ExpandConstant('{app}\SwiftClick.exe')) = 0 then break;
      end;
      CloseHandle(Process);
    end;
  end;
  try
    Log('Requesting normal shutdown of ' + Filename);
    PostMessage(Wnd, $0010, 0, 0); { WM_CLOSE, permits Bluetooth cleanup }
    Result := False;
    for Attempt := 1 to 350 do begin
      if WaitForSingleObject(Process, 100) = 0 then begin
        Result := True;
        break;
      end;
    end;
  finally
    CloseHandle(Process);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not CloseInstalledApplication() then
    Result := CustomMessage('CloseSwiftClick');
end;

function InitializeUninstall(): Boolean;
begin
  Result := CloseInstalledApplication();
  if not Result then
    SuppressibleMsgBox(CustomMessage('CloseSwiftClick'), mbError, MB_OK, IDOK);
end;
