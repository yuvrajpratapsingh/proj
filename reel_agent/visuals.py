"""Images (character sheets + consistent scenes), AI critic, image->video, placeholders."""
from __future__ import annotations
import random
from pathlib import Path
from .core import Config, log, retry, download

STYLE = ("Traditional Indian miniature painting in the style of Rajput, Pahari (Kangra) and Mughal court art: "
         "hand-painted gouache and mineral pigments on aged paper, fine brush-stroke detail, flat layered perspective, "
         "ornate floral patterns, elegant landscape, expressive almond-shaped eyes, stylised profiles, "
         "rich vermilion, lapis blue, malachite green, saffron and gold-leaf accents, visible paper grain. "
         "Not photorealistic, not 3D, no text, no letters, no watermark.")
NEG = "photorealistic, 3D render, CGI, text, watermark, modern objects, morphing face, distorted hands, blur"


def _fal(model, args):
    import fal_client
    return fal_client.subscribe(model, arguments=args, with_logs=False)


def placeholder(out: Path, seed: int, w=1080, h=1920):
    from PIL import Image, ImageDraw
    r = random.Random(seed)
    img = Image.new("RGB", (w, h), (r.randint(170, 235), r.randint(120, 190), r.randint(70, 130)))
    d = ImageDraw.Draw(img)
    for _ in range(45):
        x, y, s = r.randint(0, w), r.randint(0, h), r.randint(60, 380)
        d.ellipse([x - s, y - s, x + s, y + s], fill=(r.randint(20, 240), r.randint(20, 200), r.randint(20, 200)))
    d.rectangle([40, 40, w - 40, h - 40], outline=(212, 175, 55), width=14)
    img.save(out, quality=92)


@retry(3, 4)
def gen_char_sheet(cfg: Config, char: dict, out: Path):
    if cfg.dry_run:
        return placeholder(out, hash(char["id"]) % 1000)
    prompt = (f"{STYLE} Character reference portrait, full figure, three-quarter view, centred on plain pale "
              f"parchment background. {char['name']}: {char['visual_bible']}")
    res = _fal(cfg.t2i_model, {"prompt": prompt, "image_size": "portrait_16_9", "num_images": 1,
                               "output_format": "jpeg"})
    download(res["images"][0]["url"], out)


def scene_prompt(scene, chars, with_ref):
    cast = " ".join(f"{chars[c]['name']}: {chars[c]['visual_bible']}." for c in scene["characters"] if c in chars)
    head = ("Keep the main character IDENTICAL to the reference image (same face, hair, clothing colours, painting "
            "style). New scene: " if with_ref else "")
    return f"{head}{scene['visual_en']} {cast} {STYLE} Vertical 9:16 composition."


@retry(2, 4)
def _gen_scene_once(cfg, scene, chars, refs, out):
    if cfg.dry_run:
        return placeholder(out, scene["id"] * 7 + random.randint(0, 999))
    import fal_client
    ref = refs.get(scene["characters"][0]) if scene["characters"] else None
    if ref:
        res = _fal(cfg.edit_model, {"prompt": scene_prompt(scene, chars, True),
                                    "image_url": fal_client.upload_file(str(ref)),
                                    "aspect_ratio": "9:16", "num_images": 1, "output_format": "jpeg"})
    else:
        res = _fal(cfg.t2i_model, {"prompt": scene_prompt(scene, chars, False), "image_size": "portrait_16_9",
                                   "num_images": 1, "output_format": "jpeg"})
    download(res["images"][0]["url"], out)


CRITIC_SYS = "You are an art director checking frames for a miniature-painting video. Be strict and concrete."


def critique(llm, img, ref, scene):
    imgs = [img] + ([ref] if ref else [])
    user = f"""Image 1 = new scene frame{', Image 2 = approved character reference' if ref else ''}.
Intended scene: {scene['visual_en']}
Score 1-10: style (authentic hand-painted Indian miniature, not photoreal/3D/cartoon),
consistency (same character face/clothes as reference; use 10 if no reference),
match (depicts the intended scene). artifacts = true if any visible text/letters, watermark, extra limbs, melted faces.
Return JSON: {{"style": int, "consistency": int, "match": int, "artifacts": bool, "issues": str}}"""
    return llm.json("critic", CRITIC_SYS, user, images=imgs, max_tokens=500)


def make_scene_image(cfg, llm, scene, chars, refs, out: Path, tries=3):
    """Generate -> critique -> regenerate; keep the best-scoring attempt."""
    ref = refs.get(scene["characters"][0]) if scene["characters"] else None
    best, best_score = None, -1
    for t in range(1, tries + 1):
        tmp = out.with_suffix(f".try{t}.jpg")
        _gen_scene_once(cfg, scene, chars, refs, tmp)
        if not cfg.use_critic:
            best = tmp
            break
        c = critique(llm, tmp, ref, scene)
        score = min(c["style"], c["consistency"], c["match"]) - (5 if c["artifacts"] else 0)
        log.info("scene %d try %d: style=%s cons=%s match=%s artifacts=%s %s", scene["id"], t, c["style"],
                 c["consistency"], c["match"], c["artifacts"], c.get("issues", ""))
        if score > best_score:
            best, best_score = tmp, score
        if score >= 7:
            break
    best.replace(out)
    for p in out.parent.glob(out.stem + ".try*.jpg"):
        p.unlink()


@retry(2, 5)
def animate(cfg: Config, scene, img: Path, out: Path):
    import fal_client
    prompt = (f"{scene['animation_prompt']}. Gentle subtle motion only, the image stays a flat hand-painted Indian "
              f"miniature painting, camera {scene['camera'].replace('_', ' ')}, no morphing.")
    res = _fal(cfg.i2v_model, {"prompt": prompt, "image_url": fal_client.upload_file(str(img)),
                               "duration": "5", "negative_prompt": NEG, "cfg_scale": 0.6})
    download(res["video"]["url"], out)
