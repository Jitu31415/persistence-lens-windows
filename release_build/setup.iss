; Bangla needs Tesseract and its data, which Windows doesn't have. Stop here if the build left them out.
#ifnexist "guardian.dist\tessdata\ben.traineddata"
  #error guardian.dist\tessdata\ben.traineddata is missing. Build guardian.dist again as the README says.
#endif
#ifnexist "guardian.dist\tessdata\LICENSES.txt"
  #error guardian.dist\tessdata\LICENSES.txt is missing. It has to be shipped with Tesseract.
#endif
#if !DirExists(SourcePath + "guardian.dist\tesserocr")
  #error guardian.dist\tesserocr is missing. Build guardian.dist again as the README says.
#endif

; The image models, the rule for their scores, and their licences.
#ifnexist "guardian.dist\model.onnx"
  #error guardian.dist\model.onnx is missing. Copy it there as the README says.
#endif
#ifnexist "guardian.dist\picture.onnx"
  #error guardian.dist\picture.onnx is missing. Copy it there as the README says.
#endif
#ifnexist "guardian.dist\rule.json"
  #error guardian.dist\rule.json is missing. Copy it there as the README says.
#endif
#ifnexist "guardian.dist\model.LICENSE.txt"
  #error guardian.dist\model.LICENSE.txt is missing. It has to be shipped with model.onnx and picture.onnx.
#endif
#ifnexist "guardian.dist\body.onnx"
  #error guardian.dist\body.onnx is missing. Copy it there as the README says.
#endif
#ifnexist "guardian.dist\body.LICENSE.txt"
  #error guardian.dist\body.LICENSE.txt is missing. It has to be shipped with body.onnx.
#endif

[Setup]
AppName=System Telemetry Watchdog
AppVersion=1.1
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
; Nuitka adds an old Visual C++ runtime, which crashes the image models. vc_redist installs the current one.
Source: "guardian.dist\*"; DestDir: "{app}"; Excludes: "\msvcp140.dll,\vcruntime140.dll,\vcruntime140_1.dll,config.json,hydra.log,service_host.log,guardian.lock,\calibration,\calibration\*"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "config.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "install.bat"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Run]
; The runtime goes first: install.bat starts the app, which needs it.
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Installing Visual C++ Runtime..."; Flags: waituntilterminated
Filename: "{tmp}\install.bat"; StatusMsg: "Registering service and applying system locks..."; Flags: runhidden waituntilterminated
