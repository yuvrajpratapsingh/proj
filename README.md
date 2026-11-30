# Autonomous Book -> Hindi Miniature-Painting Reel Agent

Input: book + chapter (+ your notes or key lesson). Output: `runs/<book>-chN/reel.mp4` (1080x1920, H.264/AAC, 40-50 s),
plus `caption.txt` and `script_hi.txt`.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# ffmpeg >= 5 with libass is required:  brew install ffmpeg | sudo apt install ffmpeg | winget install ffmpeg
python setup_assets.py                                  # Devanagari subtitle font
cp .env.example .env                                    # add ANTHROPIC_API_KEY and FAL_KEY
```
- `ANTHROPIC_API_KEY`: console.anthropic.com -> API keys (story, script, scene plan, fact-check, image QA)
- `FAL_KEY`: fal.ai -> Dashboard -> Keys (FLUX images, Kontext consistency, Kling image-to-video)
- Hindi voice: Microsoft Edge TTS, free, no key. Optional ElevenLabs: set `TTS_ENGINE=elevenlabs` + key + voice id.

## Run
```bash
python run.py --dry-run --book Ikigai --chapter 1 --no-ai-video     # free pipeline test (placeholder art, tone voice)
python run.py --book Ikigai --chapter 1 --notes notes/ikigai_ch1.md   # real demo
python run.py --book "Atomic Habits" --chapter 2 --lesson "Identity drives habits"   # any other book
python run.py --book Ikigai --chapter 1 --from-stage images           # redo images onward (e.g. after editing a prompt)
```
Crash or API error? Re-run the same command; finished stages are cached in `runs/.../state.json`.

## How it works (stages)
understand -> story -> plan (script + scenes, then an LLM fact-check loop up to 3x) -> voice (TTS per scene; if total
is not 41-49 s it adjusts speech speed, else rewrites the script) -> images (character sheet, then every scene via FLUX
Kontext using that reference; Claude vision scores style/consistency/artifacts and regenerates up to 3x) -> clips
(Kling image-to-video; any failure falls back to Ken-Burns motion) -> music -> final (xfade transitions, ducked music,
Hindi ASS subtitles timed from real audio, loudnorm -14 LUFS, QA check on size/duration/audio).

## Cost per reel (approx, check current pricing)
Claude calls: cents. Images: ~7-12 x $0.04. Kling 5 s clips: ~7 x $0.25-0.30. So about $2-3 with AI video, under $1 with `--no-ai-video`.

## Honest limitations
- Facts: without `--notes`, the agent relies on the model's memory of the book. Give notes for anything you publish.
- Consistency: reference-image conditioning is good, not perfect. Scenes with 2 characters follow the first character's
  reference; the second is described in text. Check the images in `runs/.../images/` before posting.
- Music: the built-in synth is only a fallback. Put royalty-free tracks in `assets/music/` (name containing calm/hopeful/
  wistful/uplifting to match mood) or set `AI_MUSIC=true`. Do not use copyrighted tracks.
- Subtitle sync uses per-scene audio length + word-length weighting (accurate to ~0.2 s). For word-exact sync add forced alignment.
- Model IDs on fal.ai change; override via `.env` (T2I_MODEL, EDIT_MODEL, I2V_MODEL) if one is renamed.
- Always watch the reel once before uploading.
