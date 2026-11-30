"""ffmpeg editing: per-scene clips (video or Ken-Burns), voice track, Hindi ASS subtitles, final mix, QA."""
from __future__ import annotations
import json
from pathlib import Path
from .core import Config, ROOT, rel, sh, log

TRANS = ["fade", "smoothleft", "fade", "dissolve", "smoothleft", "fade", "dissolve"]


def _kb(motion, N):
    """zoompan expressions (no commas, so they survive ffmpeg filter parsing)."""
    cx, cy = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'", None
    t = f"on/{N}"
    return {
        "push_in": f"z='1+0.13*{t}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
        "pull_out": f"z='1.13-0.13*{t}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
        "pan_left": f"z=1.12:x='(iw-iw/zoom)*(1-{t})':y='ih/2-(ih/zoom/2)'",
        "pan_right": f"z=1.12:x='(iw-iw/zoom)*{t}':y='ih/2-(ih/zoom/2)'",
        "tilt_up": f"z=1.12:x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(1-{t})'",
        "tilt_down": f"z=1.12:x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*{t}'",
        "static_drift": f"z='1.05+0.03*{t}':x='(iw-iw/zoom)*(0.35+0.3*{t})':y='ih/2-(ih/zoom/2)'",
    }.get(motion, f"z='1+0.1*{t}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'")


def render_clip(cfg: Config, scene, img: Path, vid: Path | None, dur: float, out: Path):
    """Every scene -> 1080x1920@30fps clip of EXACT length `dur`."""
    W, H, F = cfg.W, cfg.H, cfg.FPS
    grade = "vignette=PI/7,format=yuv420p"
    enc = ["-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(F), "-an"]
    if vid and vid.exists():
        from .core import duration
        cd = duration(vid)
        f = min(max(dur / cd, 1.0), 1.35)          # slow down a little; freeze last frame if still short
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={F},setpts={f:.4f}*PTS,"
              f"tpad=stop_mode=clone:stop_duration=6,{grade}")
        sh(["ffmpeg", "-y", "-i", vid, "-vf", vf, "-t", f"{dur:.3f}", *enc, out])
    else:
        N = max(1, round(dur * F))
        vf = (f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
              f"zoompan={_kb(scene['camera'], N)}:d={N}:s={W}x{H}:fps={F},{grade}")
        sh(["ffmpeg", "-y", "-i", img, "-vf", vf, "-t", f"{dur:.3f}", *enc, out])


def build_voice(cfg: Config, files, durs, out: Path):
    """Pad each scene's narration to its scene length (lead silence + tail) and concatenate."""
    cmd, parts = ["ffmpeg", "-y"], []
    for i, (f, d) in enumerate(zip(files, durs)):
        cmd += ["-i", f]
        parts.append(f"[{i}:a]adelay={int(cfg.lead*1000)}:all=1,apad=whole_dur={d:.3f},atrim=0:{d:.3f},"
                     f"aresample=44100,aformat=channel_layouts=stereo[a{i}]")
    n = len(files)
    graph = ";".join(parts) + ";" + "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[out]"
    sh(cmd + ["-filter_complex", graph, "-map", "[out]", out])


def _t(s):
    cs = int(round(s * 100))
    return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"


def chunk_words(text, max_words=4, max_chars=26):
    out, cur = [], []
    for w in text.split():
        cur.append(w)
        if len(cur) >= max_words or len(" ".join(cur)) >= max_chars or w[-1] in "।?!,…":
            out.append(" ".join(cur)); cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def build_subs(cfg: Config, scenes, audio_durs, scene_durs, out: Path):
    """Subtitles timed from real per-scene audio length; words share time proportional to length."""
    ev, t0 = [], 0.0
    for s, ad, sd in zip(scenes, audio_durs, scene_durs):
        chunks = chunk_words(s["narration_hi"])
        weights = [len(c) + (6 if c[-1] in "।?!…" else 2 if c[-1] == "," else 0) for c in chunks]
        tot, t = sum(weights), t0 + cfg.lead
        for c, w in zip(chunks, weights):
            d = ad * w / tot
            ev.append(f"Dialogue: 0,{_t(t)},{_t(t + d)},Default,,0,0,0,,{c}")
            t += d
        t0 += sd
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {cfg.W}
PlayResY: {cfg.H}
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,{cfg.sub_font},72,&H00F2F8FF,&H000000FF,&H00182848,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,70,70,400,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    out.write_text(head + "\n".join(ev) + "\n", "utf-8")


def assemble(cfg: Config, clips, scene_durs, voice: Path, music: Path, subs: Path, out: Path):
    n, T = len(clips), cfg.xfade
    total = sum(scene_durs)
    cmd = ["ffmpeg", "-y"]
    for c in clips:
        cmd += ["-i", c]
    cmd += ["-i", voice, "-i", music]
    parts, prev = [], "[0:v]"
    for i in range(1, n):
        off = sum(scene_durs[:i])
        parts.append(f"{prev}[{i}:v]xfade=transition={TRANS[(i-1) % len(TRANS)]}:duration={T}:offset={off:.3f}[v{i}]")
        prev = f"[v{i}]"
    subs_path = rel(subs).replace("\\", "\\\\").replace(":", "\\:").replace(",", "\\,")
    parts.append(f"{prev}subtitles=filename={subs_path}[vout]")
    parts.append(f"[{n}:a]asplit=2[n1][n2]")
    parts.append(f"[{n+1}:a]volume=0.55[m]")
    parts.append("[m][n1]sidechaincompress=threshold=0.03:ratio=10:attack=20:release=500[duck]")
    parts.append("[duck][n2]amix=inputs=2:duration=first:dropout_transition=0,volume=2,"
                 "loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-r", str(cfg.FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-movflags", "+faststart", "-t", f"{total:.3f}", out]
    sh(cmd)


def qa(path: Path):
    info = json.loads(sh(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", path]))
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    has_a = any(s["codec_type"] == "audio" for s in info["streams"])
    d = float(info["format"]["duration"])
    problems = []
    if (v["width"], v["height"]) != (1080, 1920): problems.append(f"bad size {v['width']}x{v['height']}")
    if not 40 <= d <= 50: problems.append(f"duration {d:.1f}s outside 40-50s")
    if not has_a: problems.append("no audio track")
    return {"duration": round(d, 2), "size": f"{v['width']}x{v['height']}", "audio": has_a, "problems": problems}
