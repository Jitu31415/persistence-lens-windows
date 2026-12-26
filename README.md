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

1. Download `GuardianSetup.exe` (about 105 MB) and `uninstall.guardian.exe` from
   [Releases](https://github.com/Jitu31415/persistence-lens-windows/releases/latest).
   Keep the uninstaller somewhere safe: you can't remove the app without it.
2. Save your work, then run `GuardianSetup.exe` as administrator.

It starts at once, and again every time the computer starts. There is no window or
icon. To check that it is running, open Task Manager, choose **Details** and look for
`guardian.exe`. If it isn't there after a minute, restart the computer once.

The programs are not signed, so Windows or an antivirus may warn about them.

## Uninstall

1. On a laptop, plug in the charger. The uninstaller checks for it.
2. Run `uninstall.guardian.exe` as administrator.
3. Type the password, `God`, as soon as the box opens and press Enter.

**Type it quickly.** The app closes small windows every 10 seconds, and the password
box is one of them. If the box disappears, run the uninstaller again.

It has worked when you see `[SUCCESS]`. The service and its folder are then gone.

The uninstaller's source code has been lost, so you can't check what it does before
you run it.

## Tested on

The installer was tested on new copies of Windows Server 2022 and 2025, with the
Visual C++ runtime removed first. These are close to Windows 10 and 11, but not the
same.

| Check | Result |
| --- | --- |
| Starts straight after installing | Yes, on all 4 machines |
| Comes back when its process is ended | Yes |
| Refuses to have its service stopped or its files deleted | Yes |
| Leaves a harmless window open | Yes |
| Closes a window full of listed words | Minimised twice, closed after about 75 seconds |
| Uninstaller removes the service and the folder | Yes, on both machines tried |

Not tested: how well it recognises adult pictures, and starting again after a reboot.

## How it works

**Pictures.** Every 10 seconds it takes a picture of the window in front and scores
it with an image model.

- Every second detection closes the window in front.
- Three detections in the same app block that app for 10 minutes.

**Text.** Every 25 seconds it reads the text in the window with Windows' own text
recognition, in English, Bangla, Hindi and Urdu where those languages are
installed.

- More than five matches with the keyword list minimises the window.
- The third time, it closes the window and keeps it minimised for 10 minutes.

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
| `model.onnx` | The image model |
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
  that file it uses 0.35, or works out a value from example images in
  `calibration/safe` and `calibration/unsafe`.

An installed copy is locked, so change these before you build the installer.

### The model

`model.onnx` takes a 384 x 384 image and returns two scores, the second for adult
content. It appears to be a compressed version of
[vit-base-nsfw-detector](https://huggingface.co/AdamCodd/vit-base-nsfw-detector) by
AdamCodd (Apache 2.0).

## Building

You need Python 3.13, Visual Studio's C++ build tools and Inno Setup. Run these in the
main folder:

```powershell
pip install nuitka==4.3.5 -r requirements.txt
python -m nuitka --standalone --msvc=latest --windows-console-mode=disable --include-package=winrt --nofollow-import-to=onnxruntime.transformers,onnxruntime.quantization,onnxruntime.tools,tkinter guardian.py
python -m nuitka --onefile --msvc=latest --windows-console-mode=disable --include-module=win32timezone service_host.py
```

Then:

1. Move the new `guardian.dist` folder into `release_build`.
2. Copy `service_host.exe` and `model.onnx` into it.
3. Put Microsoft's [`vc_redist.x64.exe`](https://aka.ms/vs/17/release/vc_redist.x64.exe)
   in `release_build`.
4. Compile `release_build/setup.iss` with Inno Setup.

Keep `--msvc=latest`. Without it Nuitka may use the Zig compiler, which builds for
your own processor. The programs can then crash on other computers.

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
- It closes any front window smaller than 250 pixels in width or height, which can
  include ordinary dialogs. Save your work often.
- It makes mistakes in both directions. How often hasn't been measured.
- The service runs with full system rights.
