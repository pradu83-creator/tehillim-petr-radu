"""Generate six personalized psalm readings with Google Translate gTTS.

Uses internet access; Google Translate TTS is an unofficial endpoint and can
rate-limit or fail. Intended for a one-off GitHub Actions build, not a radio host.
"""
import html
import json
import re
import subprocess
import time
import unicodedata
from pathlib import Path

import requests
from gtts import gTTS

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
PSALMS = [112, 128, 67]
RU_CHAPTER = {112: 111, 128: 127, 67: 66}
HE_INTRO = "תפילה לברכה, לבריאות, לפרנסה טובה ולהצלחה עבור פיוטר ראדו. תהילים, מזמור מספר {chapter}."
RU_INTRO = "Молитва о благословении, здоровье, богатстве и достатке для Петра Раду. Псалом {chapter}."


def run(*args):
    subprocess.run(args, check=True)


def fetch_hebrew(chapter):
    response = requests.get(
        f"https://www.sefaria.org/api/texts/Psalms.{chapter}",
        params={"context": 0, "commentary": 0}, timeout=45,
        headers={"User-Agent": "TehillimPetrRadu/2.0"},
    )
    response.raise_for_status()
    verses = response.json().get("he")
    if not isinstance(verses, list) or not verses:
        raise ValueError(f"Missing Hebrew Psalm {chapter} from Sefaria")
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", "", str(v))) for v in verses)
    # Strip cantillation and vowel points: Google TTS reads plain Hebrew better.
    text = re.sub(r"[\u0591-\u05bd\u05bf-\u05c7]", "", text)
    text = unicodedata.normalize("NFC", text)
    if len(text) < 150:
        raise ValueError(f"Hebrew Psalm {chapter} unexpectedly short")
    return text


def make_audio(text, lang, output):
    # gTTS uses 'iw' (Google's legacy language code) for Hebrew.
    google_lang = "iw" if lang == "he" else "ru"
    raw = output.with_name(output.stem + "_raw.mp3")
    try:
        for attempt in range(1, 4):
            try:
                print(f"  TTS {output.name}: attempt {attempt}/3", flush=True)
                gTTS(text=text, lang=google_lang, slow=False, timeout=35).save(str(raw))
                if raw.stat().st_size < 2000:
                    raise RuntimeError("Google TTS returned unexpectedly small audio")
                break
            except Exception as exc:
                raw.unlink(missing_ok=True)
                if attempt == 3:
                    raise RuntimeError(f"Google TTS failed for {output.name}: {exc}") from exc
                time.sleep(8 * attempt)
        # Normalize volume and use consistent output format for all six tracks.
        run("ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
            "-af", "loudnorm=I=-17:TP=-2:LRA=11", "-ac", "1", "-ar", "24000",
            "-codec:a", "libmp3lame", "-b:a", "96k", str(output))
        if not output.exists() or output.stat().st_size < 1000:
            raise RuntimeError(f"Failed to prepare {output.name}")
    finally:
        raw.unlink(missing_ok=True)


def main():
    SITE.mkdir(parents=True, exist_ok=True)
    russian = json.loads((ROOT / "texts" / "russian.json").read_text(encoding="utf-8"))
    playlist = []
    for chapter in PSALMS:
        hebrew = fetch_hebrew(chapter)
        ru = russian.get(str(chapter))
        if not isinstance(ru, str) or len(ru) < 150:
            raise ValueError(f"Missing/incomplete Russian Psalm {chapter}")
        for lang, content, label in (
            ("he", HE_INTRO.format(chapter=chapter) + " " + hebrew, "иврит"),
            ("ru", RU_INTRO.format(chapter=RU_CHAPTER[chapter]) + " " + ru, "русский"),
        ):
            name = f"psalm_{chapter}_{lang}.mp3"
            print("Creating", name, flush=True)
            make_audio(content, lang, SITE / name)
            playlist.append({"file": name, "chapter": chapter, "language": label})
    (SITE / "playlist.json").write_text(json.dumps(playlist, ensure_ascii=False, indent=2), encoding="utf-8")
    concat = ROOT / "cycle_list.txt"
    try:
        concat.write_text("".join(f"file 'site/{item['file']}'\n" for item in playlist), encoding="utf-8")
        run("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat), "-c:a", "libmp3lame", "-b:a", "96k", str(SITE / "cycle.mp3"))
    finally:
        concat.unlink(missing_ok=True)
    print("SUCCESS: six new recordings generated", flush=True)


if __name__ == "__main__":
    main()
