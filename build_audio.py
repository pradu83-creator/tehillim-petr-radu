"""Generate six bespoke audio prayers + one seamless playlist MP3.
Requires Python 3.10+, ffmpeg and online access when building.
"""
import asyncio
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import edge_tts
import requests

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
PSALMS = [112, 128, 67]
VOICE_HE = "he-IL-AvriNeural"
VOICE_RU = "ru-RU-DmitryNeural"
HE_INTRO = "תפילה לברכה, לעושר ולפרנסה טובה עבור פיוטר ראדו. תהילים, מזמור מספר {chapter}."
RU_INTRO = "Молитва о благословении, богатстве и достатке для Петра Раду. Псалом {chapter}."
RU_CHAPTER = {112: 111, 128: 127, 67: 66}


def fetch_hebrew(chapter):
    # The traditional Jewish numbering is used for Hebrew and the link.
    url = f"https://www.sefaria.org/api/texts/Psalms.{chapter}"
    r = requests.get(url, params={"context": 0, "commentary": 0}, timeout=30)
    r.raise_for_status()
    payload = r.json()
    verses = payload.get("he")
    if not isinstance(verses, list) or not verses:
        raise ValueError(f"Sefaria did not return Hebrew verses for Psalm {chapter}")
    text = " ".join(str(v) for v in verses)
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"[\u0591-\u05af]", "", text)  # remove cantillation
    text = unicodedata.normalize("NFC", text)
    if len(text) < 150:
        raise ValueError(f"Unexpectedly short Psalm {chapter} text")
    return text


async def speak(text, voice, output):
    # Slow, clear recital. Each full psalm is split into short chunks
    # to avoid long-request service limits.
    chunks = re.split(r"(?<=[.!?׃؛])\s+", text)
    pieces = []
    buffer = ""
    for sentence in chunks:
        if len(buffer) + len(sentence) > 800 and buffer:
            pieces.append(buffer)
            buffer = ""
        buffer += " " + sentence
    if buffer.strip():
        pieces.append(buffer.strip())
    if not pieces:
        raise ValueError("Empty prayer text")
    temp = output.parent / (output.stem + "_parts")
    temp.mkdir(exist_ok=True)
    files = []
    for index, chunk in enumerate(pieces):
        path = temp / f"part{index:03d}.mp3"
            
        for attempt in range(5):
            try:
                await edge_tts.Communicate(
                    chunk, voice=voice, rate="-12%"
                ).save(str(path))
                break
            except Exception:
                if attempt == 4:
                    raise
                await asyncio.sleep(5 * (attempt + 1))
        if path.stat().st_size == 0:
            raise RuntimeError("Empty audio")
        files.append(path)
        
            
            
                
            

        
    concat = temp / "parts.txt"
    concat.write_text("".join(f"file '{p.name}'\n" for p in files), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat), "-c:a", "libmp3lame", "-b:a", "96k", str(output)], check=True)
    for item in files:
        item.unlink()
    concat.unlink()
    temp.rmdir()


async def main():
    SITE.mkdir(exist_ok=True)
    russian = json.loads((ROOT / "texts" / "russian.json").read_text(encoding="utf-8"))
    playlist = []
    for chapter in PSALMS:
        hebrew = fetch_hebrew(chapter)
        (ROOT / "texts" / f"hebrew_{chapter}.txt").write_text(hebrew, encoding="utf-8")
        ru_chapter = RU_CHAPTER[chapter]
        entries = [
            ("he", HE_INTRO.format(chapter=chapter) + " " + hebrew, VOICE_HE, "иврит"),
            ("ru", RU_INTRO.format(chapter=ru_chapter) + " " + russian[str(chapter)], VOICE_RU, "русский")
        ]
        for lang, content, voice, label in entries:
            filename = f"psalm_{chapter}_{lang}.mp3"
            print("Creating:", filename, flush=True)
            await speak(content, voice, SITE / filename)
            playlist.append({"file": filename, "chapter": chapter, "language": label})

    (SITE / "playlist.json").write_text(json.dumps(playlist, ensure_ascii=False, indent=2), encoding="utf-8")
    concat_path = ROOT / "cycle_list.txt"
    concat_path.write_text("".join(f"file 'site/{item['file']}'\n" for item in playlist), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_path), "-c:a", "libmp3lame", "-b:a", "96k", str(SITE / "cycle.mp3")], check=True)
    print("SUCCESS: six tracks and site/cycle.mp3 are ready")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
