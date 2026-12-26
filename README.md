# Persistence Lens for Windows

An adult content blocker for your own Windows PC. Like
[Persistence Lens for Android](https://github.com/Jitu31415/persistence-lens), it
looks at what is on the screen instead of using a list of websites. In the code it
is called Guardian.

> **Early version.** It closes windows without asking, and once installed it is hard
> to remove without the uninstaller, even for an administrator. Install it only on a
> computer you own, and never on someone else's without their knowledge.

## Install

You need 64-bit Windows 10 or 11.

1. Download `GuardianSetup.exe` and `uninstall guardian.exe` from
   [Releases](https://github.com/Jitu31415/persistence-lens-windows/releases/latest).
   Keep the uninstaller somewhere safe.
2. Save your work, then run `GuardianSetup.exe` as administrator.

It starts at once, and again every time the computer starts. There is no window or
icon. The programs are not signed, so Windows or an antivirus may warn about them.

## Uninstall

Run `uninstall guardian.exe` as administrator. The password is `God`.

Its source code has been lost, so you can't check what it does before you run it.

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
| `uninstall guardian.exe` | Removes an installed copy (no source) |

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

Both programs were built with Nuitka into a `guardian.dist` folder, together with
`model.onnx`. The exact build command isn't recorded here yet. Put that folder in
`release_build` with Microsoft's `VC_redist.x64.exe`, then compile `setup.iss` with
Inno Setup.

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
