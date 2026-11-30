"""Config, state (resume), retry, ffmpeg helpers."""
from __future__ import annotations
import functools, json, logging, os, re, subprocess, time
from dataclasses import dataclass
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("reel")
ROOT = Path(__file__).resolve().parent.parent


def _b(name, default):
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes")


@dataclass
class Config:
    dry_run: bool = False
    llm_model: str = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
    t2i_model: str = os.getenv("T2I_MODEL", "fal-ai/flux-pro/v1.1")
    edit_model: str = os.getenv("EDIT_MODEL", "fal-ai/flux-pro/kontext")
    i2v_model: str = os.getenv("I2V_MODEL", "fal-ai/kling-video/v2.1/standard/image-to-video")
    music_model: str = os.getenv("MUSIC_MODEL", "fal-ai/stable-audio")
    tts_engine: str = os.getenv("TTS_ENGINE", "edge")
    tts_voice: str = os.getenv("TTS_VOICE", "hi-IN-MadhurNeural")
    eleven_voice: str = os.getenv("ELEVENLABS_VOICE_ID", "")
    use_ai_video: bool = _b("USE_AI_VIDEO", True)
    use_critic: bool = _b("USE_IMAGE_CRITIC", True)
    ai_music: bool = _b("AI_MUSIC", False)
    sub_font: str = os.getenv("SUB_FONT", "Noto Sans Devanagari")
    # timing
    min_len: float = 41.0
    max_len: float = 49.0
    target_len: float = 45.0
    lead: float = 0.35   # silence before narration in each scene
    tail: float = 0.25   # silence after narration
    xfade: float = 0.4   # transition length
    W: int = 1080
    H: int = 1920
    FPS: int = 30


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "run"


def rel(p) -> str:
    """Path relative to project root (ffmpeg filter paths stay portable)."""
    return Path(p).resolve().relative_to(ROOT).as_posix()


def retry(times=3, delay=3.0):
    def deco(fn):
        @functools.wraps(fn)
        def wrap(*a, **k):
            for i in range(1, times + 1):
                try:
                    return fn(*a, **k)
                except Exception as e:
                    log.warning("%s failed (try %d/%d): %s", fn.__name__, i, times, e)
                    if i == times:
                        raise
                    time.sleep(delay * i)
        return wrap
    return deco


def sh(cmd, cwd=ROOT):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed:\n{r.stderr[-2000:]}")
    return r.stdout


def duration(path) -> float:
    return float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=nw=1:nk=1", path]))


def download(url: str, out: Path):
    r = requests.get(url, timeout=300)
    r.raise_for_status()
    Path(out).write_bytes(r.content)


class State:
    """JSON checkpoint so a crashed/interrupted run resumes where it stopped."""
    def __init__(self, path: Path):
        self.path = path
        self.d = json.loads(path.read_text("utf-8")) if path.exists() else {}

    def get(self, k, default=None):
        return self.d.get(k, default)

    def set(self, k, v):
        self.d[k] = v
        self.path.write_text(json.dumps(self.d, ensure_ascii=False, indent=2), "utf-8")

    def drop(self, keys):
        for k in keys:
            self.d.pop(k, None)
        self.path.write_text(json.dumps(self.d, ensure_ascii=False, indent=2), "utf-8")
