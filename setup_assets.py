"""Downloads the Devanagari font used for burned-in Hindi subtitles."""
import requests, pathlib
URL = "https://github.com/notofonts/notofonts.github.io/raw/main/fonts/NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Bold.ttf"
dst = pathlib.Path(__file__).parent / "assets/fonts/NotoSansDevanagari-Bold.ttf"
dst.parent.mkdir(parents=True, exist_ok=True)
if not dst.exists():
    r = requests.get(URL, timeout=60); r.raise_for_status(); dst.write_bytes(r.content)
print("font ready:", dst)
