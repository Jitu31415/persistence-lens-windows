[Setup]
AppName=System Telemetry Watchdog
AppVersion=1.0
DefaultDirName={autopf}\MyWatchdog
ArchitecturesInstallIn64BitMode=x64compatible
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputBaseFilename=GuardianSetup
Compression=lzma2/ultra64
SolidCompression=yes
SetupIconFile=icon.ico
Uninstallable=no

[Files]
Source: "guardian.dist\*"; DestDir: "{app}"; Excludes: "config.json,hydra.log,service_host.log,guardian.lock,\calibration,\calibration\*"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "config.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "install.bat"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Run]
; The runtime goes first: install.bat starts the app, which needs it.
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Installing Visual C++ Runtime..."; Flags: waituntilterminated
Filename: "{tmp}\install.bat"; StatusMsg: "Registering service and applying system locks..."; Flags: runhidden waituntilterminated
