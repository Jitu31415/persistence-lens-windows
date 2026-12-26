# Persistence Lens for Windows

An adult content blocker for your own Windows PC. Like
[Persistence Lens for Android](https://github.com/Jitu31415/persistence-lens), it
looks at what is on the screen instead of using a list of websites. In the code it
is called Guardian.

> **Early version, for people who can read the code.** It closes windows without
> asking, and the release installer makes it very hard to remove, even for an
> administrator. Install it only on a computer you own, and never on someone
> else's without their knowledge.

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

## Run it from source

You need Windows 10 or 11, Python 3, and an image model.

```powershell
pip install -r requirements.txt
python guardian.py
```

**The model is not in this repo.** Put it next to `guardian.py` as `model.onnx`. It
must take a 384 x 384 RGB image (input `1 x 3 x 384 x 384`, scaled to -1 to 1) and
return two scores, with the adult content score second.

Press `Ctrl+C` to stop it.

### Settings

- **Keywords:** `keywords.txt` is created on the first run. Put one word on each
  line, in any language.
- **Sensitivity:** `threshold` in `config.json`. A lower number blocks more. Without
  that file it uses 0.35, or works out a value from example images in
  `calibration/safe` and `calibration/unsafe`.

## Building

Both programs were built with Nuitka into a `guardian.dist` folder, which the batch
files and `setup.iss` expect. The exact build command isn't recorded here yet.

**Before sharing an installer, remove your own `calibration` folder from
`guardian.dist`.** `setup.iss` packs everything in that folder except the settings
and logs, so any images in it go to everyone who gets the installer.

## Removing it

After the test install (`install.bat`), run these as administrator:

```bat
sc stop MyWatchdogService
sc delete MyWatchdogService
rmdir /s /q "C:\Program Files\MyWatchdog"
```

After the release installer, these commands are refused. That is deliberate, so
that it can't be switched off on impulse. There is no uninstaller in this repo yet,
so don't use the release installer unless you accept that.

## Known limits

- It checks only the window in front, so content can show for several seconds
  before anything happens.
- It closes any front window smaller than 250 pixels in width or height, which can
  include ordinary dialogs. Save your work often.
- It makes mistakes in both directions. How often hasn't been measured.
- The service runs with full system rights.
