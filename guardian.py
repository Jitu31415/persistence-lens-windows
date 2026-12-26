import asyncio
import atexit
import ctypes
from ctypes import wintypes
import io
import json
import logging
import msvcrt
import os
import re
import sys
import threading
import time

import mss
import numpy as np
import onnxruntime as ort
from PIL import Image
import psutil
import win32gui
import win32process

# WinRT Bindings
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream


# --- 1. PATH & RUNTIME CONFIGURATION ---
def get_base_dir():
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()
os.chdir(BASE_DIR)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] GUARDIAN - %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(BASE_DIR, "hydra.log"), encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)

user32 = ctypes.windll.user32
LOCK_FILE = os.path.join(BASE_DIR, "guardian.lock")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
CALIBRATION_DIR = os.path.join(BASE_DIR, "calibration")
KEYWORDS_PATH = os.path.join(BASE_DIR, "keywords.txt")

# ONNX Vision Config
MODEL_PATH = os.path.join(BASE_DIR, "model.onnx")
DEFAULT_THRESHOLD = 0.35
VALID_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
INFERENCE_INTERVAL = 10.0
VISION_BLOCK_DURATION = 600.0

# WinRT OCR Config
OCR_INTERVAL = 25.0
OCR_PUNISH_DURATION = 600.0
TARGET_OCR_LANGS = ("en", "bn", "hi", "ur")

DEFAULT_KEYWORDS = [
    "anal", "anus", "arse", "ass", "asshole", "ballsack", "bastard", "bdsm",
    "bitch", "bloody", "blowjob", "bollocks", "boner", "boob", "breast",
    "bukake", "clitoris", "cock", "coon", "crap", "cum", "cunt", "damn",
    "deepthroat", "dick", "dickhead", "dildo", "douche", "douchebag", "dyke",
    "ejaculate", "erection", "erotica", "facesit", "fag", "faggot", "feck",
    "fellatio", "fetish", "footjob", "fuck", "fucker", "fucking", "g-spot",
    "gangbang", "goddamn",
]

_GLOBAL_DIR_HANDLE = None


# --- 2. PROCESS LOCKING ---
def cleanup():
    try:
        os.remove(LOCK_FILE)
    except OSError:
        pass


atexit.register(cleanup)


def lock_directory():
    """Secures a strict OS-level non-blocking lock on Byte 0 of the lock file."""
    try:
        handle = open(LOCK_FILE, "a+")
        handle.seek(0)
        handle.write("L")
        handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return handle
    except Exception as e:
        logging.warning(f"Lock denied. Another instance is active. Trace: {e}")
        return None


# --- 3. SHARED WINDOW UTILITIES ---
def get_active_window_rect(check_evasion=False):
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None, None

    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top

    if width <= 0 or height <= 0:
        return None, None

    if check_evasion and (width < 250 or height < 250):
        return "EVASION", hwnd

    return {"top": rect.top, "left": rect.left, "width": width, "height": height}, hwnd


def get_app_name(hwnd):
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return psutil.Process(pid).name()
    except Exception:
        return "UNKNOWN"


def minimize_window(hwnd):
    if hwnd:
        SW_MINIMIZE = 6
        user32.ShowWindow(hwnd, SW_MINIMIZE)


def close_window(hwnd):
    if hwnd:
        WM_CLOSE = 0x0010
        win32gui.PostMessage(hwnd, WM_CLOSE, 0, 0)


# --- 4. ONNX VISION ENGINE & FIRST-RUN CALIBRATION ---
def init_onnx_session():
    providers = ["CUDAExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider"]
    session = ort.InferenceSession(MODEL_PATH, providers=providers)
    input_name = session.get_inputs()[0].name
    logging.info(f"ONNX Session initialized with providers: {session.get_providers()}")
    return session, input_name


def preprocess_image(img_pil):
    img = img_pil.convert("RGB").resize((384, 384), Image.Resampling.BILINEAR)
    img_data = np.array(img, dtype=np.float32) / 255.0
    img_data = (img_data - 0.5) / 0.5
    img_data = np.transpose(img_data, (2, 0, 1))
    return np.expand_dims(img_data, axis=0)


def get_nsfw_score(session, input_name, img_pil):
    input_tensor = preprocess_image(img_pil)
    outputs = session.run(None, {input_name: input_tensor})
    logits = outputs[0][0]
    exp_logits = np.exp(logits - np.max(logits))
    probs = exp_logits / exp_logits.sum()
    return float(probs[1])


def _score_folder(session, input_name, folder_path):
    scores = []
    if not os.path.isdir(folder_path):
        return scores
    for fname in os.listdir(folder_path):
        if fname.lower().endswith(VALID_IMAGE_EXTS):
            fpath = os.path.join(folder_path, fname)
            try:
                with Image.open(fpath) as img:
                    scores.append(get_nsfw_score(session, input_name, img))
            except Exception as e:
                logging.warning(f"Skipping calibration image {fname}: {e}")
    return scores


def compute_optimal_threshold(safe_scores, unsafe_scores):
    safe = np.array(safe_scores, dtype=np.float32)
    unsafe = np.array(unsafe_scores, dtype=np.float32)

    if safe.max() < unsafe.min():
        return float((safe.max() + unsafe.min()) / 2.0)

    candidates = np.unique(np.concatenate([safe, unsafe]))
    best_thresh = DEFAULT_THRESHOLD
    best_f05 = -1.0

    for t in candidates:
        tp = np.sum(unsafe >= t)
        fp = np.sum(safe >= t)
        fn = np.sum(unsafe < t)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        denom = (0.25 * precision) + recall
        f05 = (1.25 * precision * recall / denom) if denom > 0 else 0.0

        if f05 > best_f05:
            best_f05 = f05
            best_thresh = float(t)

    return best_thresh


def load_or_calibrate_threshold(session, input_name):
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if "threshold" in cfg:
                thresh = float(cfg["threshold"])
                logging.info(f"Loaded calibrated threshold: {thresh:.4f}")
                return thresh
        except Exception as e:
            logging.warning(f"Failed to read {CONFIG_PATH}, recalibrating: {e}")

    logging.info("First run detected. Running ONNX threshold calibration...")
    safe_dir = os.path.join(CALIBRATION_DIR, "safe")
    unsafe_dir = os.path.join(CALIBRATION_DIR, "unsafe")
    safe_scores = _score_folder(session, input_name, safe_dir)
    unsafe_scores = _score_folder(session, input_name, unsafe_dir)

    if not safe_scores or not unsafe_scores:
        logging.warning(
            f"Insufficient calibration data (safe={len(safe_scores)}, unsafe={len(unsafe_scores)}). "
            f"Falling back to {DEFAULT_THRESHOLD}."
        )
        return DEFAULT_THRESHOLD

    threshold = compute_optimal_threshold(safe_scores, unsafe_scores)
    cfg = {
        "threshold": round(threshold, 4),
        "safe_count": len(safe_scores),
        "unsafe_count": len(unsafe_scores),
        "safe_max": round(float(max(safe_scores)), 4),
        "unsafe_min": round(float(min(unsafe_scores)), 4),
    }

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

    logging.info(f"Calibration complete. Saved threshold={cfg['threshold']} to {CONFIG_PATH}")
    return cfg["threshold"]


def vision_watchdog_thread(session, input_name, threshold):
    app_violations = {}
    blocked_apps = {}
    mini_violation = 0

    with mss.mss() as sct:
        while True:
            try:
                rect, hwnd = get_active_window_rect(check_evasion=True)

                if hwnd:
                    app_name = get_app_name(hwnd)

                    if app_name in blocked_apps:
                        if time.time() < blocked_apps[app_name]:
                            logging.info(f"Block active for {app_name}. Preemptive termination.")
                            close_window(hwnd)
                            time.sleep(INFERENCE_INTERVAL)
                            continue
                        else:
                            logging.info(f"Block expired for {app_name}.")
                            del blocked_apps[app_name]

                if rect == "EVASION":
                    logging.warning("Spatial evasion detected. Executing termination.")
                    close_window(hwnd)
                elif rect and hwnd:
                    sct_img = sct.grab(rect)
                    screenshot = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                    score = get_nsfw_score(session, input_name, screenshot)

                    if score >= threshold:
                        current_time = time.time()
                        logging.warning(
                            f"Vision violation flagged for {app_name} (score={score:.4f}, threshold={threshold:.4f})."
                        )
                        mini_violation += 1

                        if mini_violation >= 2:
                            close_window(hwnd)
                            mini_violation = 0

                        if app_name != "UNKNOWN":
                            violations = app_violations.get(app_name, 0) + 1
                            app_violations[app_name] = violations

                            if violations >= 3:
                                logging.warning(
                                    f"Threshold met. Enforcing {VISION_BLOCK_DURATION}s block on {app_name}."
                                )
                                blocked_apps[app_name] = current_time + VISION_BLOCK_DURATION
                                app_violations[app_name] = 0
            except Exception as e:
                logging.error(f"Vision loop error: {e}")

            time.sleep(INFERENCE_INTERVAL)


# --- 5. MULTILINGUAL WINRT OCR ENGINE ---
def load_keyword_pattern(path):
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("# One keyword per line (UTF-8, any language). Lines starting with # are ignored.\n")
            f.write("\n".join(DEFAULT_KEYWORDS) + "\n")
        logging.info(f"Created default keyword list at {path}")

    with open(path, "r", encoding="utf-8") as f:
        terms = [
            re.escape(line.strip())
            for line in f
            if line.strip() and not line.lstrip().startswith("#")
        ]

    if not terms:
        logging.warning(f"No active keywords found in {path}.")
        return None

    logging.info(f"Loaded {len(terms)} multilingual keywords from {path}")
    return re.compile(r"(?<!\w)(?:" + "|".join(terms) + r")(?!\w)", re.IGNORECASE | re.UNICODE)


def init_ocr_engines(target_prefixes=TARGET_OCR_LANGS):
    engines = []
    loaded_tags = []

    for lang in OcrEngine.available_recognizer_languages:
        tag = lang.language_tag.lower()
        if any(tag.startswith(p) for p in target_prefixes):
            engine = OcrEngine.try_create_from_language(lang)
            if engine:
                engines.append(engine)
                loaded_tags.append(lang.language_tag)

    if not engines:
        fallback = OcrEngine.try_create_from_user_profile_languages()
        if fallback:
            engines.append(fallback)
            loaded_tags.append("user-profile-default")

    logging.info(f"Initialized WinRT OCR engines: {loaded_tags}")
    return engines


async def extract_optical_text(ocr_engines):
    rect, hwnd = get_active_window_rect(check_evasion=False)
    if not rect:
        return "", None
    try:
        with mss.mss() as sct:
            sct_img = sct.grab(rect)
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

        img = img.resize((max(1, img.width // 2), max(1, img.height // 2)), Image.Resampling.BILINEAR)

        img_byte_arr = io.BytesIO()
        img.save(img_byte_arr, format="PNG")
        image_bytes = bytearray(img_byte_arr.getvalue())

        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(image_bytes)
        await writer.store_async()
        await writer.flush_async()
        stream.seek(0)

        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()

        extracted_chunks = []
        for engine in ocr_engines:
            result = await engine.recognize_async(bitmap)
            if result.text:
                extracted_chunks.append(result.text)

        return "\n".join(extracted_chunks), hwnd
    except Exception as e:
        logging.error(f"OCR extraction exception: {e}")
        return "", None


async def optical_watchdog_loop():
    keyword_pattern = load_keyword_pattern(KEYWORDS_PATH)
    ocr_engines = init_ocr_engines()

    if not ocr_engines or keyword_pattern is None:
        logging.critical("OCR engines or keyword pattern unavailable. Optical watchdog disabled.")
        while True:
            await asyncio.sleep(3600)

    punished_windows = {}
    soft_eject = 0

    while True:
        screen_text, hwnd = await extract_optical_text(ocr_engines)
        now = time.time()

        punished_windows = {h: exp for h, exp in punished_windows.items() if exp > now}

        if screen_text and hwnd:
            if hwnd in punished_windows:
                logging.info(f"Window {hwnd} under active OCR penalty. Minimizing.")
                minimize_window(hwnd)
            else:
                violations = keyword_pattern.findall(screen_text)
                if len(violations) > 5:
                    soft_eject += 1
                    logging.warning(
                        f"Semantic violations detected ({len(violations)} matches, streak={soft_eject})."
                    )
                    if soft_eject >= 3:
                        close_window(hwnd)
                        punished_windows[hwnd] = now + OCR_PUNISH_DURATION
                        soft_eject = 0
                    else:
                        minimize_window(hwnd)

        await asyncio.sleep(OCR_INTERVAL)


# --- 6. MAIN ENTRYPOINT ---
async def main():
    global _GLOBAL_DIR_HANDLE
    _GLOBAL_DIR_HANDLE = lock_directory()
    if not _GLOBAL_DIR_HANDLE:
        print("[SYSTEM] Lock denied. Guardian is already active.", flush=True)
        return

    try:
        session, input_name = init_onnx_session()
    except Exception as e:
        logging.critical(f"ONNX Runtime initialization failed: {e}")
        sys.exit(1)

    threshold = load_or_calibrate_threshold(session, input_name)

    logging.info("Guardian initialized.")
    threading.Thread(
        target=vision_watchdog_thread,
        args=(session, input_name, threshold),
        daemon=True,
    ).start()

    await optical_watchdog_loop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Guardian terminated by keyboard interrupt.")
    except Exception as e:
        logging.critical(f"Guardian event loop crashed: {e}")