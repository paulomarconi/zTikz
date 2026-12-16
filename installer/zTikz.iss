; zTikz installer (Inno Setup 7). Don't compile this directly: run installer\build.ps1, which
; builds the program first and passes in AppVersion, SourceDir (the program folder) and OutputDir.

#ifndef AppVersion
  #error Run installer\build.ps1 instead of compiling this file directly
#endif
#define AppExe "zTikz.exe"
#define AppUrl "https://github.com/paulomarconi/zTikz"
; These two names are also in register_with_windows() in zTikz\main.py
#define AppMutexName "zTikzEditorRunning"
#define AppUserModelID "paulomarconi.zTikz"

[Setup]
; Never change AppId: it is how an upgrade finds the installed version
AppId={{6E0B7C0D-6F0A-4B53-9C43-2D7F6A1E5B8C}
AppName=zTikz
AppVersion={#AppVersion}
AppVerName=zTikz {#AppVersion}
AppPublisher=Paulo Loma Marconi
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}/issues
AppUpdatesURL={#AppUrl}/releases
VersionInfoVersion={#AppVersion}
AppMutex={#AppMutexName}
; Current user by default (no admin prompt); the user can choose "all users" instead
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\zTikz
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 10 1809, the oldest version Qt 6 supports
MinVersion=10.0.17763
ChangesAssociations=yes
SetupIconFile=zTikz.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName=zTikz
WizardStyle=modern dynamic
Compression=lzma2/ultra64
SolidCompression=yes
OutputDir={#OutputDir}
OutputBaseFilename=zTikz-{#AppVersion}-setup
#ifdef SignTool
SignTool={#SignTool}
SignedUninstaller=yes
#endif

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
en.OpenWith=Add zTikz to the "Open with" menu of .tex and .tikz files
es.OpenWith=Añadir zTikz al menú "Abrir con" de los archivos .tex y .tikz
en.DocumentType=TikZ drawing
es.DocumentType=Dibujo TikZ
en.GetMiKTeX=Open the MiKTeX download page
es.GetMiKTeX=Abrir la página de descarga de MiKTeX
en.NoLatex=zTikz needs a LaTeX distribution to show your drawings, and none was found on this computer. Install MiKTeX or TeX Live; zTikz will then find it by itself.
es.NoLatex=zTikz necesita una distribución de LaTeX para mostrar los dibujos y no se encontró ninguna en este equipo. Instale MiKTeX o TeX Live; zTikz la encontrará automáticamente.
en.RemoveUserData=Do you also want to delete your zTikz preamble and settings?%n%nChoose No if you plan to install zTikz again.
es.RemoveUserData=¿Desea eliminar también su preámbulo y su configuración de zTikz?%n%nElija No si piensa volver a instalar zTikz.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "openwith"; Description: "{cm:OpenWith}"

[InstallDelete]
; An upgrade replaces the bundled libraries completely, so no outdated ones are left behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
#ifdef SignTool
Source: "{#SourceDir}\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion signonce
#else
Source: "{#SourceDir}\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
#endif
Source: "{#SourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\zTikz"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\zTikz"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Registry]
; "Open with" only: the user's default program for these files is left alone
Root: HKA; Subkey: "Software\Classes\zTikz.Document"; ValueType: string; ValueData: "{cm:DocumentType}"; Flags: uninsdeletekey; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\zTikz.Document\DefaultIcon"; ValueType: string; ValueData: "{app}\{#AppExe},0"; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\zTikz.Document\shell\open\command"; ValueType: string; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\.tex"; Flags: uninsdeletekeyifempty; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\.tex\OpenWithProgids"; ValueType: string; ValueName: "zTikz.Document"; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\.tikz"; Flags: uninsdeletekeyifempty; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\.tikz\OpenWithProgids"; ValueType: string; ValueName: "zTikz.Document"; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: openwith

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,zTikz}"; Flags: nowait postinstall skipifsilent
Filename: "https://miktex.org/download"; Description: "{cm:GetMiKTeX}"; Flags: shellexec nowait postinstall skipifsilent; Check: LatexMissing

[Code]
{ Looks where zTikz\utils\latex.py looks: PATH first, then the usual install folders }
function LatexMissing: Boolean;
var
  Year, Arch: TFindRec;
  Root: String;
begin
  Result := False;
  if FileSearch('pdflatex.exe', GetEnv('PATH')) <> '' then Exit;
  if FileExists(ExpandConstant('{localappdata}\Programs\MiKTeX\miktex\bin\x64\pdflatex.exe')) then Exit;
  if FileExists(ExpandConstant('{commonpf64}\MiKTeX\miktex\bin\x64\pdflatex.exe')) then Exit;
  Root := ExpandConstant('{sd}\texlive\');
  if FindFirst(Root + '*', Year) then
  try
    repeat
      if FindFirst(Root + Year.Name + '\bin\*', Arch) then
      try
        repeat
          if FileExists(Root + Year.Name + '\bin\' + Arch.Name + '\pdflatex.exe') then Exit;
        until not FindNext(Arch);
      finally
        FindClose(Arch);
      end;
    until not FindNext(Year);
  finally
    FindClose(Year);
  end;
  Result := True;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and LatexMissing then
  begin
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('NoLatex');
    WizardForm.FinishedLabel.AdjustHeight;
    WizardForm.RunList.Top := WizardForm.FinishedLabel.Top + WizardForm.FinishedLabel.Height + ScaleY(8);
  end;
end;

{ The preamble and settings belong to the user: keep them unless asked to delete them. An
  all-users uninstall may run under another (administrator) account, so it never asks. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep <> usPostUninstall) or UninstallSilent or IsAdminInstallMode then Exit;
  if MsgBox(CustomMessage('RemoveUserData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
  begin
    DelTree(ExpandConstant('{localappdata}\zTikz'), True, True, True);
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\zTikz\zTikz');
    RegDeleteKeyIfEmpty(HKCU, 'Software\zTikz');
  end;
end;
