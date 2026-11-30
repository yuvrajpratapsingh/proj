import argparse, logging, sys
from reel_agent.core import Config
from reel_agent.agent import ReelAgent, STAGES

ap = argparse.ArgumentParser(description="Autonomous book-chapter -> Hindi miniature-painting Instagram Reel")
ap.add_argument("--book", required=True)
ap.add_argument("--chapter", required=True)
ap.add_argument("--lesson", help="key lesson (use when you have no notes)")
ap.add_argument("--notes", help="path to your own chapter notes (strongly recommended: grounds the facts)")
ap.add_argument("--dry-run", action="store_true", help="no APIs: fixtures + placeholder art + tone voice (tests the pipeline)")
ap.add_argument("--no-ai-video", action="store_true", help="free Ken-Burns motion instead of image-to-video")
ap.add_argument("--from-stage", choices=STAGES, help="redo this stage and everything after it")
a = ap.parse_args()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
cfg = Config(dry_run=a.dry_run)
if a.no_ai_video:
    cfg.use_ai_video = False
try:
    print("\nDONE ->", ReelAgent(cfg, a.book, a.chapter, a.lesson, a.notes).run(a.from_stage))
except Exception as e:
    print(f"\nFAILED: {e}\nFix the cause and re-run the same command: finished stages are cached.", file=sys.stderr)
    sys.exit(1)
