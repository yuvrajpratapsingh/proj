"""LLM-driven stages: understand -> story -> script+scenes -> review -> retime."""
from __future__ import annotations
from .core import log

CAMERAS = ["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "static_drift"]

UNDERSTAND_SYS = """You are a rigorous literary analyst. Extract the central message of ONE book chapter.
Hard rules: never invent facts, statistics, quotes or anecdotes. If source notes are given, they are
authoritative - use only them. If not, use only what you are highly confident the chapter says, set
confidence accordingly, and put shaky items in do_not_claim. Do not reproduce long passages (copyright)."""

STORY_SYS = """You are an award-winning Indian storyteller for short-form video. Turn a book lesson into an ORIGINAL
fictional micro-story (Indian setting, relatable, emotional, one clear arc: situation -> conflict -> turning point ->
resolution). It must dramatise the lesson WITHOUT claiming the story happened in the book. Max 2 recurring characters.
Each character needs a precise, reusable 'visual_bible' (age, face shape, beard/hair, exact clothing colours, turban/
jewellery, one distinctive detail) so painters can reproduce them identically."""

PLAN_SYS = """You are a scriptwriter + storyboard director for 40-50 second Hindi Instagram Reels.
Write natural SPOKEN Hindi in Devanagari (simple words, short sentences, emotional rhythm; no English letters).
Scene 1 narration = a scroll-stopping hook (<=12 words). Last scene = memorable conclusion that credits the book once
and ends with a reflective question. 6-8 scenes. Visual descriptions are in English for a miniature-painting artist:
describe composition, characters (by id), setting, light, colours - flat layered miniature perspective, NO text/letters,
NO modern objects unless the story needs them. 'animation_prompt' = what gently moves (flame flicker, cloth sway,
clay spinning, birds, clouds, water) - subtle, painting-like motion only."""

REVIEW_SYS = """You are a strict editor and fact-checker. Judge a Hindi reel script against the chapter facts."""


def understand(llm, book, chapter, lesson, notes):
    user = f"""Book: {book}
Chapter: {chapter}
User-provided key lesson: {lesson or 'none'}
Source notes (authoritative if present):
{notes or 'NONE'}

Return JSON: {{"chapter_title": str, "core_message": str, "key_ideas": [str], "conclusion": str,
"safe_facts": [claims that are certainly in the chapter], "do_not_claim": [easily-misattributed things],
"confidence": "high|medium|low"}}"""
    return llm.json("understand", UNDERSTAND_SYS, user)


def make_story(llm, und):
    user = f"""Chapter understanding:
{und}

Return JSON: {{"title": str, "lesson_link": "how the story embodies the core message",
"setting": str, "characters": [{{"id": "snake_case", "name": str, "role": str, "visual_bible": str}}],
"beats": [5-7 short story beats]}}"""
    return llm.json("story", STORY_SYS, user)


def make_plan(llm, und, story, target_words, feedback=None):
    user = f"""Chapter understanding:
{und}

Story:
{story}

Constraints:
- Total Hindi narration about {target_words} words (range {target_words-10}-{target_words+10}) so it speaks in ~45s.
- camera must be one of {CAMERAS}.
- characters = list of character ids from the story present in that scene (may be empty).
{"- FIX THESE ISSUES FROM THE PREVIOUS DRAFT: " + str(feedback) if feedback else ""}

Return JSON: {{"title_hi": str, "music_mood": "calm|hopeful|wistful|uplifting",
"scenes": [{{"id": 1, "narration_hi": str, "visual_en": str, "characters": [str], "camera": str,
"animation_prompt": str, "mood": str}}], "caption_hi": "Instagram caption in Hindi + 5 hashtags"}}"""
    return llm.json("plan", PLAN_SYS, user, max_tokens=8000)


def validate_plan(plan, story):
    ids = {c["id"] for c in story["characters"]}
    sc = plan.get("scenes", [])
    if not 5 <= len(sc) <= 9:
        raise ValueError(f"need 5-9 scenes, got {len(sc)}")
    for i, s in enumerate(sc, 1):
        s["id"] = i
        s["characters"] = [c for c in s.get("characters", []) if c in ids]
        if s.get("camera") not in CAMERAS:
            s["camera"] = "static_drift"
        if not s.get("narration_hi", "").strip() or not s.get("visual_en", "").strip():
            raise ValueError(f"scene {i} incomplete")
    return plan


def words(plan):
    return sum(len(s["narration_hi"].split()) for s in plan["scenes"])


def review(llm, und, plan, target_words):
    user = f"""Chapter facts: {und}
Plan: {plan}
Word count: {words(plan)} (target {target_words} +-12)

Check: (1) misrepresents the book or invents facts/quotes/stats? (2) Hindi natural, spoken, Devanagari only?
(3) strong hook in scene 1? (4) memorable ending? (5) visuals paintable, no text-in-image, characters by id?
(6) word count in range?
Return JSON: {{"ok": bool, "issues": [specific fixes]}}. Be strict but only flag real problems."""
    return llm.json("review", REVIEW_SYS, user)


def retime(llm, plan, target_words):
    """Rewrite ONLY the narration to hit a new word budget; visuals stay untouched."""
    cur = [s["narration_hi"] for s in plan["scenes"]]
    user = f"""Current narrations (one per scene, in order): {cur}
Total words now: {words(plan)}. Rewrite them to total about {target_words} words, same meaning, same
number of scenes, same hook and ending, natural spoken Hindi.
Return JSON: {{"narrations": [str, ...]}} with exactly {len(cur)} items."""
    out = llm.json("retime", PLAN_SYS, user)["narrations"]
    if len(out) != len(cur):
        raise ValueError("retime changed scene count")
    for s, t in zip(plan["scenes"], out):
        s["narration_hi"] = t
    log.info("retimed script: %d -> %d words", sum(len(c.split()) for c in cur), words(plan))
    return plan
