"""Generate six personalized psalm audio tracks offline with eSpeak NG + FFmpeg.
Designed for GitHub Actions ubuntu-latest and the existing GitHub Pages workflow.
"""
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
PSALMS = [112, 128, 67]
RU_CHAPTER = {112: 111, 128: 127, 67: 66}
HE_INTRO = "תפילה לברכה, לבריאות, לפרנסה טובה ולהצלחה עבור פיוטר ראדו. תהילים, מזמור מספר {chapter}."
RU_INTRO = "Молитва о благословении, здоровье, богатстве и достатке для Петра Раду. Псалом {chapter}."


def command(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def ensure_voice_engine():
    if not shutil.which("espeak-ng"):
        print("Installing offline eSpeak NG speech engine...", flush=True)
        command(["sudo", "apt-get", "update", "-qq"])
        command(["sudo", "apt-get", "install", "-y", "espeak-ng"])
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg missing (workflow must install ffmpeg)")
    voices = subprocess.check_output(["espeak-ng", "--voices"], text=True)
    languages = set()
    for line in voices.splitlines()[1:]:
        cols = line.split()
        if len(cols) > 1:
            languages.add(cols[1].split("-")[0])
    for language in ("he", "ru"):
        if language not in languages:
            raise RuntimeError(
                f"This installed eSpeak NG lacks the '{language}' voice. "
                "Do not generate audio in another language by mistake."
            )


def fetch_hebrew(chapter):
    response = requests.get(
        f"https://www.sefaria.org/api/texts/Psalms.{chapter}",
        params={"context": 0, "commentary": 0},
        timeout=45,
        headers={"User-Agent": "TehillimPetrRadu/1.0"},
    )
    response.raise_for_status()
    verses = response.json().get("he")
    if not isinstance(verses, list) or not verses:
        raise ValueError(f"Sefaria returned no Hebrew verses for Psalm {chapter}")
    text = " ".join(str(v) for v in verses)
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"[\u0591-\u05af]", "", text)
    text = unicodedata.normalize("NFC", text)
    if len(text) < 150:
        raise ValueError(f"Hebrew Psalm {chapter} unexpectedly short")
    return text


def speak(text, lang, output):
    wav = output.with_suffix(".wav")
    try:
        command(
            ["espeak-ng", "-v", lang, "-s", "125", "-p", "45", "-w", str(wav), "--stdin"],
            input=text.encode("utf-8"),
        )
        if not wav.exists() or wav.stat().st_size < 2000:
            raise RuntimeError(f"Audio generation failed for {output.name}")
        command([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
            "-ac", "1", "-ar", "24000", "-codec:a", "libmp3lame",
            "-b:a", "64k", str(output),
        ])
        if not output.exists() or output.stat().st_size < 1000:
            raise RuntimeError(f"MP3 generation failed for {output.name}")
    finally:
        wav.unlink(missing_ok=True)


def main():
    ensure_voice_engine()
    SITE.mkdir(parents=True, exist_ok=True)
    russian = json.loads((ROOT / "texts" / "russian.json").read_text(encoding="utf-8"))
    playlist = []
    for chapter in PSALMS:
        hebrew = fetch_hebrew(chapter)
        (ROOT / "texts" / f"hebrew_{chapter}.txt").write_text(hebrew, encoding="utf-8")
        ru_chapter = RU_CHAPTER[chapter]
        if not isinstance(russian.get(str(chapter)), str) or len(russian[str(chapter)]) < 150:
            raise ValueError(f"Missing or incomplete Russian Psalm {chapter}")
        entries = [
            ("he", HE_INTRO.format(chapter=chapter) + " " + hebrew, "иврит"),
            ("ru", RU_INTRO.format(chapter=ru_chapter) + " " + russian[str(chapter)], "русский"),
        ]
        for lang, content, label in entries:
            filename = f"psalm_{chapter}_{lang}.mp3"
            print("Creating:", filename, flush=True)
            speak(content, lang, SITE / filename)
            playlist.append({"file": filename, "chapter": chapter, "language": label})

    (SITE / "playlist.json").write_text(json.dumps(playlist, ensure_ascii=False, indent=2), encoding="utf-8")
    concat_path = ROOT / "cycle_list.txt"
    try:
        concat_path.write_text("".join(f"file 'site/{item['file']}'\n" for item in playlist), encoding="utf-8")
        command([
            "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat_path), "-c:a", "libmp3lame", "-b:a", "64k",
            str(SITE / "cycle.mp3"),
        ])
    finally:
        concat_path.unlink(missing_ok=True)
    print("SUCCESS: six tracks and site/cycle.mp3 are ready", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
