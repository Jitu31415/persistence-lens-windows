# Persistence Lens for Windows

An adult content blocker for your own Windows PC. Like
[Persistence Lens for Android](https://github.com/Jitu31415/persistence-lens), it
looks at what is on the screen instead of using a list of websites. In the code it
is called Guardian.

> **Early version.** It closes windows without asking, and once installed it is hard
> to remove without the uninstaller, even for an administrator. Install it only on a
> computer you own, and never on someone else's without their knowledge.

## Install

You need 64-bit Windows 10 or 11. Everything else is included.

1. Download `GuardianSetup.exe` (about 167 MB) and `uninstall.guardian.exe` from
   [Releases](https://github.com/Jitu31415/persistence-lens-windows/releases/latest).
   Keep the uninstaller somewhere safe: you can't remove the app without it.
   If you have version 1.0, uninstall it first.
2. Save your work, then run `GuardianSetup.exe` as administrator.

It starts at once, and again every time the computer starts. There is no window or
icon. To check that it is running, open Task Manager, choose **Details** and look for
`guardian.exe`. If it isn't there after a minute, restart the computer once.

The programs are not signed, so Windows or an antivirus may warn about them.

## Uninstall

1. On a laptop, plug in the charger. The uninstaller checks for it.
2. Run `uninstall.guardian.exe` as administrator.
3. Type the password, `God`, as soon as the box opens and press Enter.

It has worked when you see `[SUCCESS]`. The service and its folder are then gone.

The uninstaller's source code has been lost, so you can't check what it does before
you run it.

## Tested on

The installer of version 1.1 was tested on new copies of Windows Server 2022 and 2025, with the
Visual C++ runtime removed first. These are close to Windows 10 and 11, but not the
same.

| Check | Result |
| --- | --- |
| Starts straight after installing | Yes, on all 4 machines |
| Comes back when its process is ended | Yes |
| Refuses to have its service stopped or its files deleted | Yes |
| Leaves harmless windows open, also small ones and Bangla text | Yes |
| Leaves Windows' own wallpapers open | 27 of 28. An abstract one with shiny orange shapes was closed |
| Closes a window full of listed English or Bangla words | Minimised twice, closed after about 65 seconds |
| Uninstaller removes the service and the folder | Yes, on both machines tried |

It used about 510 MB of memory, and 4 to 8% of a processor with 4 cores while nothing on
the screen changed.

Not tested: starting again after a reboot, and installing over version 1.0.

## How it works

**Pictures.** Every 10 seconds it takes a picture of the window in front and scores
it with three image models.

- Two detections in a row, or three within a minute, close the window in front. A single
  one does nothing.
- Closing the same app twice within 10 minutes blocks that app for 10 minutes.

**Text.** Every 25 seconds it reads the text in the window with Windows' own text
recognition, in English. Windows has none for Bangla, so the app brings
[Tesseract](https://github.com/tesseract-ocr/tesseract) for that, which also works
without internet. Hindi and Urdu are not read.

- More than five matches with the keyword list minimises the window. Swear words and
  words that health pages use, such as "breast", count only a tenth.
- The third time within 10 minutes of the last, it closes the window and keeps it
  minimised for 10 minutes.

**Staying on.** A Windows service starts it with the computer and restarts it if it
stops. The service appears in Windows as "System Telemetry Watchdog".

## Privacy

Screenshots are checked in memory. `guardian.py` doesn't save or upload them, and
has no network code. It does keep a log, `hydra.log`, with the names of apps where
something was detected.

## Files

| File | What it does |
| --- | --- |
| `guardian.py` | Checks the screen and closes windows |
| `service_host.py` | The Windows service that keeps it running |
| `install.bat` | Test install, **without** the locks |
| `release_build/setup.iss` | Inno Setup recipe for the installer |
| `release_build/install.bat` | Install step used by the installer, **with** the locks |
| `release_build/config.json` | The sensitivity the installer uses |
| `model.onnx`, `picture.onnx`, `model.LICENSE.txt` | The two picture models and their licence |
| `body.onnx`, `body.LICENSE.txt` | The body model and its licence |
| `rule.json` | Turns the scores of the models into one |
| `tessdata/` | Tesseract's Bangla data and the licences that go with it |
| `uninstall guardian.exe` | Removes an installed copy (no source). GitHub shows it as `uninstall.guardian.exe` in Releases |

## Run it from source

You need Windows 10 or 11 and Python 3 (built with 3.13).

```powershell
git clone https://github.com/Jitu31415/persistence-lens-windows.git
cd persistence-lens-windows
pip install -r requirements.txt
copy release_build\config.json config.json
python guardian.py
```

Press `Ctrl+C` to stop it.

### Settings

- **Keywords:** `keywords.txt` is created on the first run. Put one word on each
  line, in any language.
- **Sensitivity:** `threshold` in `config.json`. A lower number blocks more. Without
  that file it uses 0.86, or works out a value from example images in
  `calibration/safe` and `calibration/unsafe`.

An installed copy is locked, so change these before you build the installer.

### The models

Two models judge the picture as a whole:

- `model.onnx` appears to be a compressed version of
  [vit-base-nsfw-detector](https://huggingface.co/AdamCodd/vit-base-nsfw-detector) by
  AdamCodd (Apache 2.0).
- `picture.onnx` is
  [nsfw-image-detection-384](https://huggingface.co/Marqo/nsfw-image-detection-384) by
  Marqo (Apache 2.0), converted to ONNX.

`body.onnx` looks for exposed body parts. It runs at 640 px on the whole window, and at
320 px on the window and three parts of it. It is `640m` from
[NudeNet](https://github.com/notAI-tech/NudeNet) (AGPL-3.0), also used in the Android app.

`rule.json` turns their four scores into one from 0 to 1. It is a set of 25 small decision
trees. The window is flagged from `threshold` on.

## Building

You need Python 3.13 and Inno Setup. Nuitka downloads the Zig compiler if it isn't there.
Use a new virtual environment, so that nothing else gets into the installer. Run these in
the main folder:

```powershell
pip install nuitka==4.3.5 -r requirements.txt
$env:LDFLAGS = "-mcpu=x86_64"
python -m nuitka --standalone --zig --target-arch=x86_64 --windows-console-mode=disable --include-package=winrt --include-package=tesserocr --include-data-dir=tessdata=tessdata --nofollow-import-to=onnxruntime.transformers,onnxruntime.quantization,onnxruntime.tools,tkinter guardian.py
python -m nuitka --onefile --zig --target-arch=x86_64 --windows-console-mode=disable --include-module=win32timezone service_host.py
```

Then:

1. Move the new `guardian.dist` folder into `release_build`.
2. Copy `service_host.exe`, the three `.onnx` files, `rule.json` and both `LICENSE.txt`
   files into it.
3. Put Microsoft's [`vc_redist.x64.exe`](https://aka.ms/vs/17/release/vc_redist.x64.exe)
   in `release_build`.
4. Compile `release_build/setup.iss` with Inno Setup.

Keep the `LDFLAGS` line. Without it Zig adds a library made for your own processor, and
the programs can then crash on other computers.

If the new `guardian.exe` stops at once, delete `msvcp140.dll` and both `vcruntime140` files
next to it. They are too old for the image models. `setup.iss` leaves them out by itself.

`setup.iss` leaves out the `calibration` folder, because those images can be
screenshots of your own screen. Keep it that way if you share the installer.

`install.bat` in the main folder is for testing and skips the locks. To remove a
test install, run these as administrator:

```bat
sc stop MyWatchdogService
sc delete MyWatchdogService
rmdir /s /q "C:\Program Files\MyWatchdog"
```

After the real installer these commands are refused. That is deliberate, so that it
can't be switched off on impulse. Use the uninstaller instead.

## Known limits

- It checks only the window in front, so content can show for several seconds
  before anything happens.
- It makes mistakes in both directions. On 684 windows with ordinary pictures that
  were not used to make the rule, it wrongly flagged 4 (0.6%).
  Shiny abstract shapes and metal are the usual mistakes. Save your work often.
- It misses adult pictures too. In tests on 155 of them, with a rule fitted without the
  picture being judged, it caught about 89% at full size, 82% when they were 240 pixels
  high and 70% at 160 pixels. The limit is set high on purpose, to avoid false alarms.
- The service runs with full system rights.
