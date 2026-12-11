; The Windows setup wizard for Sloth Tune (decision 263), built by installer/build.py with Inno Setup 6:
;   iscc /DAppVersion=1.42 /DRepo=<repo> /O<out> installer/slothtune.iss
;
; It installs for this Windows user only (no administrator password): the app in
; %LOCALAPPDATA%\Programs\Sloth Tune, a Start-menu entry and a desktop one. What the app
; writes - runs, settings, the robot projects in Documents\Sloth Tune - is never in the app's folder, so an
; update or an uninstall leaves it alone.
;
; Updates (decision 264): the app downloads the next release's setup and runs it silently; the [Run]
; entry with Check: WizardSilent starts the new version when it is done.

#ifndef AppVersion
  #define AppVersion "0.0"
#endif
#ifndef Repo
  #define Repo ".."
#endif

[Setup]
AppId={{6B0E5B2A-6C1F-4E7D-9A51-51071745A261}
AppName=Sloth Tune
AppVersion={#AppVersion}
AppVerName=Sloth Tune {#AppVersion}
AppPublisher=FRC 1745
AppPublisherURL=https://github.com/Stuart1745/slothtune
AppSupportURL=https://github.com/Stuart1745/slothtune
AppUpdatesURL=https://github.com/Stuart1745/slothtune/releases
DefaultDirName={localappdata}\Programs\Sloth Tune
DefaultGroupName=Sloth Tune
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputBaseFilename=SlothTune-{#AppVersion}-setup
SetupIconFile={#Repo}\build\installer\slothtune.ico
UninstallDisplayIcon={app}\Sloth Tune.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no
LicenseFile={#Repo}\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#Repo}\dist\Sloth Tune\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; An update replaces the whole app folder: nothing from the old version lingers.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Sloth Tune"; Filename: "{app}\Sloth Tune.exe"; Comment: "Tune and check the swerve drive"
; Stuart 12-10: "I would like the slothtune installer to put an icon on the desktop to launch". Always,
; not a ticked task: an update runs silently and keeps an earlier install's unticked choice, so a laptop
; set up before never got one. Every install and update puts it back; the uninstall removes it.
Name: "{autodesktop}\Sloth Tune"; Filename: "{app}\Sloth Tune.exe"; WorkingDir: "{app}"; Comment: "Tune and check the swerve drive"

[Run]
Filename: "{app}\Sloth Tune.exe"; Description: "Start Sloth Tune now"; Flags: nowait postinstall skipifsilent
; An update (silent): start the new version as soon as it is in place.
Filename: "{app}\Sloth Tune.exe"; Flags: nowait runasoriginaluser; Check: WizardSilent

[Messages]
FinishedLabel=Sloth Tune is installed. It needs WPILib 2026 to build and deploy robot code: the app's Installers button gets it. Your robot projects are in Documents\Sloth Tune.
