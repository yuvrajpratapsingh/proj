"""Hindi TTS (Edge free / ElevenLabs) and background music (local > AI > synth)."""
from __future__ import annotations
import asyncio, os, random
from pathlib import Path
import requests
from .core import Config, ROOT, log, retry, sh, duration, download


@retry(3, 3)
def _tts_one(cfg: Config, text: str, pct: int, out: Path):
    if cfg.dry_run:  # fake voice: tone whose length ~ spoken length
        sec = max(1.0, len(text.split()) / 2.4 / (1 + pct / 100))
        sh(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=f=220:d={sec:.2f}", "-af", "volume=0.3", out])
    elif cfg.tts_engine == "elevenlabs":
        r = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{cfg.eleven_voice}?output_format=mp3_44100_128",
            headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
            json={"text": text, "model_id": "eleven_multilingual_v2",
                  "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.35,
                                     "speed": min(1.2, max(0.7, 1 + pct / 100))}}, timeout=120)
        r.raise_for_status()
        out.write_bytes(r.content)
    else:
        import edge_tts
        asyncio.run(edge_tts.Communicate(text, cfg.tts_voice, rate=f"{pct:+d}%").save(str(out)))


def tts_scenes(cfg, scenes, pct, outdir: Path):
    """Per-scene narration audio -> list of (path, seconds). Per-scene audio = exact subtitle/scene timing."""
    res = []
    for s in scenes:
        p = outdir / f"scene_{s['id']:02d}.mp3"
        _tts_one(cfg, s["narration_hi"], pct, p)
        res.append((p, duration(p)))
    return res


def make_music(cfg: Config, mood: str, total: float, out: Path):
    srcdir = ROOT / "assets" / "music"
    local = [p for p in srcdir.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a")]
    fade = f"afade=t=in:d=1.5,afade=t=out:st={total-2.5:.2f}:d=2.5,aresample=44100"
    if local:
        tagged = [p for p in local if mood in p.stem.lower()]
        src = random.choice(tagged or local)
        log.info("music: local file %s", src.name)
        sh(["ffmpeg", "-y", "-stream_loop", "-1", "-i", src, "-t", f"{total:.2f}", "-af", fade, "-ac", "2", out])
        return
    if cfg.ai_music and not cfg.dry_run:
        try:
            import fal_client
            res = fal_client.subscribe(cfg.music_model, arguments={
                "prompt": f"soft {mood} Indian classical ambient, tanpura drone, gentle sitar and flute, no drums, "
                          "cinematic, instrumental", "seconds_total": 47}, with_logs=False)
            tmp = out.with_suffix(".src.wav")
            download(res["audio_file"]["url"], tmp)
            sh(["ffmpeg", "-y", "-stream_loop", "-1", "-i", tmp, "-t", f"{total:.2f}", "-af", fade, "-ac", "2", out])
            return
        except Exception as e:
            log.warning("AI music failed (%s) -> synth fallback", e)
    log.info("music: synthesized ambient drone (drop royalty-free tracks in assets/music/ for better results)")
    notes = [146.83, 220.0, 293.66, 369.99]
    cmd = ["ffmpeg", "-y"]
    for f in notes:
        cmd += ["-f", "lavfi", "-i", f"sine=f={f}:d={total:.2f}"]
    graph = ("[0][1][2][3]amix=inputs=4:normalize=0,lowpass=f=900,tremolo=f=0.22:d=0.45,"
             "aecho=0.8:0.85:700:0.35,volume=1.8," + fade + "[a]")
    sh(cmd + ["-filter_complex", graph.replace("amix=inputs=4:normalize=0", "amix=inputs=4"), "-map", "[a]",
              "-ac", "2", out])
