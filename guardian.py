import asyncio
import atexit
import ctypes
from ctypes import wintypes
import io
import json
import logging
import math
import msvcrt
import os
import re
import sys
import threading
import time
import unicodedata

import mss
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps, ImageStat
import psutil
import win32gui
import win32process

# WinRT Bindings
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

# Tesseract reads Bangla, which Windows' own text recognition doesn't offer. One thread is enough.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
try:
    import tesserocr
except ImportError:
    tesserocr = None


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
PICTURE_MODEL_PATH = os.path.join(BASE_DIR, "picture.onnx")
BODY_MODEL_PATH = os.path.join(BASE_DIR, "body.onnx")
RULE_PATH = os.path.join(BASE_DIR, "rule.json")
DEFAULT_THRESHOLD = 0.86
# Each model alone makes too many mistakes, so rule.json turns four scores into one: two models that judge the
# picture, and the body model on several parts of the window (close) and on the whole window in more detail (whole).
# It was fitted on 1853 ordinary windows and 663 adult pictures.
BODY_CLOSE_SIZE = 320
BODY_WHOLE_SIZE = 640
BODY_EXPOSED = [2, 3, 4, 6, 14]
VALID_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
INFERENCE_INTERVAL = 10.0
VISION_BLOCK_DURATION = 600.0
# One flagged picture is often a mistake, so a window is only closed after two checks in a row
# or three within a minute, and an app is only blocked after two closings within ten minutes.
IN_A_ROW_GAP = 2.5 * INFERENCE_INTERVAL
FLAG_WINDOW = 60.0
FLAGS_IN_WINDOW = 3
CLOSINGS_TO_BLOCK = 2
STRIKE_MEMORY = 600.0

# WinRT OCR Config
OCR_INTERVAL = 25.0
OCR_PUNISH_DURATION = 600.0
TARGET_OCR_LANGS = ("en", "bn", "hi", "ur")

# Text is read from the full picture: at half size, words of normal size were missed.
TESSDATA_DIR = os.path.join(BASE_DIR, "tessdata")
OCR_MAX_WIDTH = 2560
BANGLA_LETTER = re.compile("[\u0980-\u09ff]")

DEFAULT_KEYWORDS = [
    "anal", "anus", "arse", "ass", "asshole", "ballsack", "bastard", "bdsm",
    "bitch", "bloody", "blowjob", "bollocks", "boner", "boob", "breast",
    "bukake", "clitoris", "cock", "coon", "crap", "cum", "cunt", "damn",
    "deepthroat", "dick", "dickhead", "dildo", "douche", "douchebag", "dyke",
    "ejaculate", "erection", "erotica", "facesit", "fag", "faggot", "feck",
    "fellatio", "fetish", "footjob", "fuck", "fucker", "fucking", "g-spot",
    "gangbang", "goddamn",
    # Explicit words the Android list already had
    "fingering", "bukkake", "creampie", "porn", "sex", "MILF", "pornography",
    "xxx", "nsfw", "nude", "naked", "pussy", "boobs", "tits", "handjob",
    "erotic", "bondage", "threesome", "incest", "lolita", "teen porn",
    "bareback",
    # English: other forms of the words above
    "blowjobs", "blow job", "blow jobs", "handjobs", "hand job", "hand jobs",
    "footjobs", "foot job", "rimjob", "rimjobs", "boobjob", "titjob", "titfuck",
    "titty", "titties", "cocks", "cunts", "pussies", "dildos", "clit", "clits",
    "cumshot", "cumshots", "creampies", "gangbangs", "gangbanged", "threesomes",
    "orgy", "orgies", "milfs", "gilf", "nudes", "deepthroating", "facesitting",
    "facefuck", "throatfuck", "assfuck", "buttfuck", "ejaculating", "bukkakes",
    # English: acts, genres and toys
    "porno", "pornos", "pornographic", "pornstar", "pornstars", "softcore",
    "sextape", "sexcam", "sexting", "camgirl", "camgirls", "cam girls",
    "hentai", "ahegao", "futanari", "lolicon", "shotacon", "femdom",
    "dominatrix", "cuckold", "shemale", "ladyboy", "upskirt", "downblouse",
    "cameltoe", "camel toe", "doggystyle", "doggy style",
    "fisting", "strapon", "buttplug", "butt plug", "fleshlight", "ballgag",
    "ball gag", "jerk off", "jerking off", "jack off", "jacking off", "fapping",
    "cunnilingus", "anilingus", "bestiality", "zoophilia", "nympho",
    "literotica",
    # English: site names and spellings that dodge filters
    "pornhub", "xvideos", "xnxx", "xhamster", "redtube", "youporn", "spankbang",
    "eporner", "brazzers", "chaturbate", "stripchat", "bongacams", "livejasmin",
    "rule34", "nhentai", "e-hentai", "p0rn", "pr0n", "s3x",
    # Bangla in English letters. Left out on purpose: chudi (bangles), magi, voda, dhon, choti alone (small)
    "choda", "chuda", "chodachudi", "chudachudi", "chodon", "chudai", "chudbo",
    "chudlam", "chudte", "chudche", "chudmu", "bhoda", "gudmarani",
    "choti golpo", "chotigolpo", "bangla choti", "choti kahini", "desi mms",
    # Bangla: চোদা and its forms
    "চোদা", "চুদা", "চোদার", "চুদার", "চোদাচুদি", "চুদাচুদি", "চোদাচুদির",
    "চুদাচুদির", "চোদন", "চোদনের", "চোদনলীলা", "চোদনবাজ", "চোদনখোর", "চোদে",
    "চুদে", "চোদো", "চুদো", "চুদি", "চুদব", "চুদবো", "চুদবে", "চুদমু", "চুদলাম",
    "চুদল", "চুদলো", "চুদছে", "চুদছি", "চুদতে", "চুদেছে", "চুদেছি", "চুদিয়ে",
    "চুদিয়েছি", "চোদাতে", "চুদাতে", "চোদাই", "চুদাই", "চোদাবো", "চোদানো",
    # Bangla: body words with one sexual sense. Left out on purpose: বাড়া (increase), ধন (wealth), মাল (goods), দুধ (milk)
    "গুদ", "গুদে", "গুদের", "গুদটা", "গুদমারা", "গুদমারানি", "ভোদা", "ভোদার",
    "ভোদায়", "ভোদাটা", "ভুদা", "ভুদার", "বাঁড়া", "বাঁড়ার", "বাঁড়াটা", "ধোন",
    "ধোনের", "ধোনে", "ধোনটা", "পোঁদ মারা", "পুটকি মারা", "ঠাপ", "ঠাপানো",
    "ঠাপাতে", "ঠাপাচ্ছে", "ঠাপাচ্ছি", "ঠাপালাম",
    # Bangla: pornography and erotic stories. Left out on purpose: চটি alone (sandals)
    "পর্ন", "পর্নো", "পর্ণ", "পর্ণো", "পর্নের", "পর্নস্টার", "পর্ন স্টার",
    "পর্নোগ্রাফি", "পর্নোগ্রাফির", "পর্ণোগ্রাফি", "পর্নোগ্রাফিক", "পর্নোছবি",
    "পর্নহাব", "ব্লু ফিল্ম", "ব্লুফিল্ম", "চটি গল্প", "চটিগল্প", "চটি গল্পের",
    "বাংলা চটি", "চটি কাহিনী", "চটি কাহিনি", "নগ্ন ছবি", "নগ্ন ভিডিও",
    "উলঙ্গ ছবি", "উলঙ্গ ভিডিও", "ন্যাংটা ছবি", "ন্যাংটা ভিডিও", "নুড ছবি",
    "নুড ভিডিও", "নুডস",
    # Bangla: English words in Bangla letters
    "সেক্স", "সেক্সের", "সেক্সভিডিও", "থ্রিসাম", "গ্যাংব্যাং", "ব্লোজব",
    "ব্লো জব", "হ্যান্ডজব", "ডিপথ্রোট", "ক্রিমপাই", "ডিলডো", "মিল্ফ", "হেনতাই",
    "হেন্টাই", "ইরোটিক", "ইরোটিকা", "এক্সএক্সএক্স", "ট্রিপল এক্স",
]

# Swear words and words that health pages use, as in the Android app's second list. Ten of them count as one.
WEAK_KEYWORDS = frozenset((
    "anus", "arse", "ass", "bastard", "bitch", "bloody", "bollocks", "boner", "boob",
    "breast", "clitoris", "coon", "crap", "damn", "dickhead", "douche", "douchebag",
    "dyke", "erection", "fag", "faggot", "feck",
))
WEAK_WEIGHT = 0.1
TEXT_LIMIT = 5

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
def get_active_window_rect():
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None, None

    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top

    if width <= 0 or height <= 0:
        return None, None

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
def init_models():
    """The two picture models, the body model and the rule that turns their scores into one."""
    options = ort.SessionOptions()
    options.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
    models = [
        ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])
        for path in (MODEL_PATH, PICTURE_MODEL_PATH, BODY_MODEL_PATH)
    ]
    with open(RULE_PATH, "r", encoding="utf-8") as f:
        rule = json.load(f)
    logging.info("All image models loaded.")
    return *models, rule


def to_tensor(img_pil, size, resample):
    img = np.asarray(img_pil.convert("RGB").resize((size, size), resample), dtype=np.float32) / 255.0
    return np.transpose(img, (2, 0, 1))[None]


def get_picture_score(session, img_pil, resample, adult):
    """How sure a picture model is; adult says which of its two outputs means adult content."""
    tensor = (to_tensor(img_pil, 384, resample) - 0.5) / 0.5
    logits = session.run(None, {session.get_inputs()[0].name: tensor})[0][0]
    probs = np.exp(logits - np.max(logits))
    return float(probs[adult] / probs.sum())


def get_body_score(session, img_pil, size):
    """How sure the body model is of the clearest exposed body part, or 0."""
    tensor = to_tensor(img_pil, size, Image.Resampling.BILINEAR)
    classes = session.run(None, {"images": tensor})[0][0][4:]
    found = classes.max(axis=0)[np.isin(classes.argmax(axis=0), BODY_EXPOSED)]
    return float(found.max()) if found.size else 0.0


def body_views(img):
    """The whole picture and, if it is clearly longer one way, three squares along it."""
    side = min(img.size)
    spare = max(img.size) - side
    views = [img]
    if spare >= side / 5:
        for i in range(3):
            x, y = (spare * i // 2, 0) if img.width > img.height else (0, spare * i // 2)
            views.append(img.crop((x, y, x + side, y + side)))
    return views


def combine(rule, parts):
    total = rule["start"]
    for tree in rule["trees"]:
        node = tree[0]
        while len(node) > 1:
            part, limit, low, high = node
            node = tree[low if parts[part] <= limit else high]
        total += node[0]
    return 1.0 / (1.0 + math.exp(-total))


def get_adult_score(models, img_pil):
    """Returns the score that decides, from 0 to 1, and the four it is made of."""
    first_model, second_model, body_model, rule = models
    parts = (
        get_picture_score(first_model, img_pil, Image.Resampling.BILINEAR, 1),
        get_picture_score(second_model, img_pil, Image.Resampling.BICUBIC, 0),
        max(get_body_score(body_model, view, BODY_CLOSE_SIZE) for view in body_views(img_pil)),
        get_body_score(body_model, img_pil, BODY_WHOLE_SIZE),
    )
    return combine(rule, parts), parts


def _score_folder(models, folder_path):
    scores = []
    if not os.path.isdir(folder_path):
        return scores
    for fname in os.listdir(folder_path):
        if fname.lower().endswith(VALID_IMAGE_EXTS):
            fpath = os.path.join(folder_path, fname)
            try:
                with Image.open(fpath) as img:
                    scores.append(get_adult_score(models, img)[0])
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


def load_or_calibrate_threshold(models):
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
    safe_scores = _score_folder(models, safe_dir)
    unsafe_scores = _score_folder(models, unsafe_dir)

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


class VisionStrikes:
    """Decides what a flagged picture leads to. Old strikes expire instead of adding up for days."""

    def __init__(self):
        self.flags = {}
        self.closings = {}
        self.last_flagged = {}

    def check(self, app, flagged, now):
        """Returns (close the window, block the app) for one check of the window in front."""
        if not flagged:
            self.last_flagged.pop(app, None)
            return False, False

        previous = self.last_flagged.get(app)
        in_a_row = previous is not None and now - previous <= IN_A_ROW_GAP
        self.last_flagged[app] = now
        flags = [t for t in self.flags.get(app, []) if now - t <= FLAG_WINDOW] + [now]
        self.flags[app] = flags
        if not in_a_row and len(flags) < FLAGS_IN_WINDOW:
            return False, False

        self.flags[app] = []
        self.last_flagged.pop(app, None)
        closings = [t for t in self.closings.get(app, []) if now - t <= STRIKE_MEMORY] + [now]
        block = app != "UNKNOWN" and len(closings) >= CLOSINGS_TO_BLOCK
        self.closings[app] = [] if block else closings
        return True, block


def vision_watchdog_thread(models, threshold):
    strikes = VisionStrikes()
    blocked_apps = {}
    last_shot = None

    with mss.mss() as sct:
        while True:
            try:
                rect, hwnd = get_active_window_rect()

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

                if rect and hwnd:
                    sct_img = sct.grab(rect)
                    # Nothing changed since the last check: keep its score, which spares the processor.
                    shot = (sct_img.size, sct_img.bgra)
                    if shot != last_shot:
                        screenshot = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                        score, parts = get_adult_score(models, screenshot)
                        last_shot = shot

                    current_time = time.time()
                    flagged = score >= threshold
                    close, block = strikes.check(app_name, flagged, current_time)

                    if flagged:
                        logging.warning(
                            f"Vision violation flagged for {app_name} (score={score:.4f}, threshold={threshold:.4f}, "
                            f"picture={parts[0]:.3f}/{parts[1]:.3f}, body={parts[2]:.3f}/{parts[3]:.3f})."
                        )
                    if close:
                        logging.warning(f"Confirmed on repeated checks. Closing {app_name}.")
                        close_window(hwnd)
                    if block:
                        logging.warning(
                            f"Threshold met. Enforcing {VISION_BLOCK_DURATION}s block on {app_name}."
                        )
                        blocked_apps[app_name] = current_time + VISION_BLOCK_DURATION
            except Exception as e:
                logging.error(f"Vision loop error: {e}")

            time.sleep(INFERENCE_INTERVAL)


# --- 5. MULTILINGUAL WINRT OCR ENGINE ---
# Python's \w leaves out vowel signs, so a short Bangla word would also match inside a longer one.
# These are the combining marks of Latin, Arabic/Urdu, Devanagari and Bangla.
WORD_CHAR = (
    r"[\w\u0300-\u036f\u0610-\u061a\u064b-\u065f\u0670"
    r"\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963"
    r"\u0981-\u0983\u09bc-\u09cd\u09d7\u09e2\u09e3]"
)
ZERO_WIDTH = re.compile("[\u200b-\u200d\u2060\ufeff]")


def normalize_text(text):
    """Bangla letters such as \u09df can be stored in two ways; make the screen text and the list agree."""
    return ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", text))


def load_keyword_pattern(path):
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("# One keyword per line (UTF-8, any language). Lines starting with # are ignored.\n")
            f.write("\n".join(DEFAULT_KEYWORDS) + "\n")
        logging.info(f"Created default keyword list at {path}")

    with open(path, "r", encoding="utf-8") as f:
        terms = [
            re.escape(normalize_text(line.strip()))
            for line in f
            if line.strip() and not line.lstrip().startswith("#")
        ]
    terms.sort(key=len, reverse=True)

    if not terms:
        logging.warning(f"No active keywords found in {path}.")
        return None

    logging.info(f"Loaded {len(terms)} multilingual keywords from {path}")
    return re.compile(f"(?<!{WORD_CHAR})(?:" + "|".join(terms) + f")(?!{WORD_CHAR})", re.IGNORECASE)


def text_score(words):
    return sum(WEAK_WEIGHT if w.lower() in WEAK_KEYWORDS else 1 for w in words)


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


def init_bangla_ocr():
    """Returns the Tesseract engine, or None; the rest of the app works without it."""
    if tesserocr is None or not os.path.exists(os.path.join(TESSDATA_DIR, "ben.traineddata")):
        logging.warning("Tesseract or its Bangla data is missing. Bangla letters won't be read.")
        return None
    try:
        engine = tesserocr.PyTessBaseAPI(path=TESSDATA_DIR + os.sep, lang="ben", psm=tesserocr.PSM.AUTO)
        logging.info("Initialized Tesseract for Bangla.")
        return engine
    except Exception as e:
        logging.error(f"Tesseract initialization failed: {e}")
        return None


def read_bangla(engine, img):
    """Returns only the words with Bangla letters: Windows reads the English, which must not count twice."""
    try:
        gray = img.convert("L")
        if ImageStat.Stat(gray).median[0] < 128:  # dark mode
            gray = ImageOps.invert(gray)
        engine.SetImage(gray)
        return " ".join(w for w in engine.GetUTF8Text().split() if BANGLA_LETTER.search(w))
    except Exception as e:
        logging.error(f"Bangla OCR exception: {e}")
        return ""


async def extract_optical_text(ocr_engines, bangla_ocr=None):
    rect, hwnd = get_active_window_rect()
    if not rect:
        return "", None
    try:
        with mss.mss() as sct:
            sct_img = sct.grab(rect)
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

        if img.width > OCR_MAX_WIDTH:
            height = max(1, img.height * OCR_MAX_WIDTH // img.width)
            img = img.resize((OCR_MAX_WIDTH, height), Image.Resampling.BILINEAR)

        bangla_text = await asyncio.to_thread(read_bangla, bangla_ocr, img) if bangla_ocr else ""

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

        extracted_chunks = [bangla_text] if bangla_text else []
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
    bangla_ocr = init_bangla_ocr()

    if not (ocr_engines or bangla_ocr) or keyword_pattern is None:
        logging.critical("OCR engines or keyword pattern unavailable. Optical watchdog disabled.")
        while True:
            await asyncio.sleep(3600)

    punished_windows = {}
    soft_eject = 0
    last_eject = 0.0

    while True:
        screen_text, hwnd = await extract_optical_text(ocr_engines, bangla_ocr)
        now = time.time()

        punished_windows = {h: exp for h, exp in punished_windows.items() if exp > now}

        if screen_text and hwnd:
            if hwnd in punished_windows:
                logging.info(f"Window {hwnd} under active OCR penalty. Minimizing.")
                minimize_window(hwnd)
            else:
                violations = keyword_pattern.findall(normalize_text(screen_text))
                if text_score(violations) > TEXT_LIMIT:
                    soft_eject = soft_eject + 1 if now - last_eject <= STRIKE_MEMORY else 1
                    last_eject = now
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
        models = init_models()
    except Exception as e:
        logging.critical(f"ONNX Runtime initialization failed: {e}")
        sys.exit(1)

    threshold = load_or_calibrate_threshold(models)

    logging.info("Guardian initialized.")
    threading.Thread(
        target=vision_watchdog_thread,
        args=(models, threshold),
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