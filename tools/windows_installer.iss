; Windows-Installer für Dopamine Diaries (Inno Setup 6).
; Baut aus build\dist\Dopamine Diaries\ (PyInstaller-Ordner) die Datei build\installer\Dopamine-Diaries-Setup-<Version>.exe.
; Aufruf (macht .github/workflows/windows.yml):  iscc /DAppVersion=0.5.0 tools\windows_installer.iss
;
; - Installiert nur für die angemeldete Person (keine Administrator-Rechte nötig) nach
;   %LOCALAPPDATA%\Programs\Dopamine Diaries.
; - Die Daten liegen getrennt davon in %APPDATA%\Dopamine Diaries und bleiben beim Deinstallieren erhalten.
; - Die App braucht Microsofts WebView2 (in Windows 11 eingebaut, in Windows 10 meist über Edge vorhanden).
;   Fehlt es, weist der Installer darauf hin.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Dopamine Diaries"
#define SrcDir "..\build\dist\Dopamine Diaries"

[Setup]
AppId={{8C5E2F7A-4D1B-4E8C-9A3F-6B2D7E1C5A90}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Theresa Dunand
AppCopyright=© 2026 Theresa Dunand · GPL-3.0
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; kein LicenseFile: die GPL muss man zum Benutzen nicht annehmen, deshalb keine Zustimmungs-Seite
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\{#AppName}.exe
UninstallDisplayName={#AppName}
OutputDir=..\build\installer
OutputBaseFilename=Dopamine-Diaries-Windows-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebView2Key = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2Key32 = 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasWebView2(): Boolean;
var
  V: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, WebView2Key32, 'pv', V) and (V <> '') and (V <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM, WebView2Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, WebView2Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if (CurStep = ssPostInstall) and (not WizardSilent()) and (not HasWebView2()) then
  begin
    if MsgBox('Dopamine Diaries braucht „Microsoft Edge WebView2“, das auf diesem Rechner fehlt.' + #13#10 + #13#10 +
              'Jetzt die Download-Seite von Microsoft öffnen? Dort „Evergreen Bootstrapper“ herunterladen und ausführen.',
              mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/', '', '', SW_SHOWNORMAL, ewNoWait, Code);
  end;
end;
