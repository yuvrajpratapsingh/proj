"""The orchestrator: stage machine with checkpoints, retries, QA loops and graceful fallbacks."""
from __future__ import annotations
import json, shutil
from pathlib import Path
from . import planner as P, visuals as V, audio as A, editor as E
from .core import Config, ROOT, State, log, slugify, rel
from .llm import LLM
from .mock import MockLLM

STAGES = ["understand", "story", "plan", "voice", "images", "clips", "music", "final"]


class ReelAgent:
    def __init__(self, cfg: Config, book: str, chapter, lesson: str | None = None, notes_path: str | None = None):
        self.cfg, self.book, self.chapter, self.lesson = cfg, book, chapter, lesson
        self.notes = Path(notes_path).read_text("utf-8") if notes_path else None
        self.dir = ROOT / "runs" / slugify(f"{book}-ch{chapter}")
        for sub in ("chars", "images", "clips", "audio", "scenes"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        self.st = State(self.dir / "state.json")
        self.llm = MockLLM() if cfg.dry_run else LLM(cfg)

    # ---------- orchestration ----------
    def run(self, restart_from: str | None = None):
        if restart_from:
            self.st.drop(STAGES[STAGES.index(restart_from):])
        for name in STAGES:
            if self.st.get(name) is not None:
                log.info("== %s: cached, skipping", name)
                continue
            log.info("== %s", name)
            self.st.set(name, getattr(self, f"stage_{name}")())
        return ROOT / self.st.get("final")["video"]

    # ---------- stages ----------
    def stage_understand(self):
        u = P.understand(self.llm, self.book, self.chapter, self.lesson, self.notes)
        if u.get("confidence") == "low" and not self.notes:
            log.warning("LOW confidence about chapter content and no --notes given. Provide notes or --lesson.")
        return u

    def stage_story(self):
        return P.make_story(self.llm, self.st.get("understand"))

    def stage_plan(self):
        und, story, fb = self.st.get("understand"), self.st.get("story"), None
        target = 100
        plan = None
        for attempt in range(3):
            try:
                plan = P.validate_plan(P.make_plan(self.llm, und, story, target, fb), story)
            except ValueError as e:
                fb = [str(e)]; log.warning("plan invalid: %s", e); continue
            r = P.review(self.llm, und, plan, target)
            if r.get("ok"):
                return plan
            fb = r["issues"]; log.warning("review issues: %s", fb)
        if plan is None:
            raise RuntimeError("could not produce a valid plan")
        log.warning("accepting last draft with unresolved review issues: %s", fb)
        return plan

    def stage_voice(self):
        """TTS -> measure -> adapt speed, or rewrite script, until total runtime lands in 41-49s."""
        cfg, plan = self.cfg, self.st.get("plan")
        pct, n, pad = 0, len(plan["scenes"]), cfg.lead + cfg.tail
        for attempt in range(5):
            res = A.tts_scenes(cfg, plan["scenes"], pct, self.dir / "audio")
            speech = sum(d for _, d in res)
            total = speech + n * pad
            log.info("voice try %d: speed %+d%% -> %.1fs", attempt + 1, pct, total)
            if cfg.min_len <= total <= cfg.max_len:
                durs = [d for _, d in res]
                return {"pct": pct, "files": [rel(p) for p, _ in res], "audio_durs": durs,
                        "scene_durs": [d + pad for d in durs], "total": round(total, 2)}
            normal, want = speech * (1 + pct / 100), cfg.target_len - n * pad
            new_pct = round((normal / want - 1) * 100)
            if -10 <= new_pct <= 15:
                pct = new_pct
            else:   # speed change alone would sound unnatural -> ask the LLM to rewrite the narration
                P.retime(self.llm, plan, round(P.words(plan) * want / normal))
                self.st.set("plan", plan); pct = 0
        raise RuntimeError("could not fit narration into 41-49s")

    def stage_images(self):
        story, plan = self.st.get("story"), self.st.get("plan")
        chars = {c["id"]: c for c in story["characters"]}
        refs = {}
        for cid, c in chars.items():
            p = self.dir / "chars" / f"{cid}.jpg"
            if not p.exists():
                V.gen_char_sheet(self.cfg, c, p)
            refs[cid] = p
        out = []
        for s in plan["scenes"]:
            p = self.dir / "images" / f"scene_{s['id']:02d}.jpg"
            if not p.exists():
                V.make_scene_image(self.cfg, self.llm, s, chars, refs, p)
            out.append(rel(p))
        return out

    def stage_clips(self):
        out = []
        for s, img in zip(self.st.get("plan")["scenes"], self.st.get("images")):
            p = self.dir / "clips" / f"scene_{s['id']:02d}.mp4"
            if self.cfg.use_ai_video and not self.cfg.dry_run and not p.exists():
                try:
                    V.animate(self.cfg, s, ROOT / img, p)
                except Exception as e:
                    log.warning("scene %d: AI video failed (%s) -> Ken-Burns fallback", s["id"], e)
            out.append(rel(p) if p.exists() else None)
        return out

    def stage_music(self):
        v = self.st.get("voice")
        p = self.dir / "audio" / "music.wav"
        A.make_music(self.cfg, self.st.get("plan").get("music_mood", "calm"), sum(v["scene_durs"]) + 1, p)
        return rel(p)

    def stage_final(self):
        cfg, plan, v = self.cfg, self.st.get("plan"), self.st.get("voice")
        clips = []
        for i, (s, img, vid, d) in enumerate(zip(plan["scenes"], self.st.get("images"), self.st.get("clips"),
                                                 v["scene_durs"])):
            last = i == len(plan["scenes"]) - 1
            c = self.dir / "scenes" / f"clip_{s['id']:02d}.mp4"
            E.render_clip(cfg, s, ROOT / img, ROOT / vid if vid else None, d + (0 if last else cfg.xfade), c)
            clips.append(c)
        voice, subs = self.dir / "audio" / "voice.wav", self.dir / "subs.ass"
        E.build_voice(cfg, [ROOT / f for f in v["files"]], v["scene_durs"], voice)
        E.build_subs(cfg, plan["scenes"], v["audio_durs"], v["scene_durs"], subs)
        out = self.dir / "reel.mp4"
        E.assemble(cfg, clips, v["scene_durs"], voice, ROOT / self.st.get("music"), subs, out)
        report = E.qa(out)
        (self.dir / "caption.txt").write_text(plan.get("caption_hi", ""), "utf-8")
        (self.dir / "script_hi.txt").write_text("\n".join(s["narration_hi"] for s in plan["scenes"]), "utf-8")
        log.info("QA: %s", report)
        if report["problems"]:
            log.warning("QA problems: %s", report["problems"])
        return {"video": rel(out), "qa": report}
