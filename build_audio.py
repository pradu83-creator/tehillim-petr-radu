"""Build six Psalm audio tracks locally with eSpeak NG, ffmpeg and Sefaria."""
import json
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
SITE = ROOT / 'site'
PSALMS = [112, 128, 67]
RU_CHAPTER = {112: 111, 128: 127, 67: 66}
HE_INTRO = 'תפילה לברכה, לבריאות, לשפע ולפרנסה טובה עבור פיוטר ראדו. תהילים, מזמור מספר {chapter}.'
RU_INTRO = 'Молитва о благословении, здоровье, богатстве и достатке для Петра Раду. Псалом {chapter}.'


def fetch_hebrew(chapter):
    url = f'https://www.sefaria.org/api/texts/Psalms.{chapter}'
    response = requests.get(url, params={'context': 0, 'commentary': 0}, timeout=35)
    response.raise_for_status()
    data = response.json()
    verses = data.get('he')
    if not isinstance(verses, list) or not verses:
        raise ValueError(f'No Hebrew text for Psalm {chapter}')
    text = ' '.join(map(str, verses))
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'[\u0591-\u05af]', '', text)
    text = unicodedata.normalize('NFC', text)
    if len(text) < 150:
        raise ValueError(f'Hebrew text unexpectedly short for Psalm {chapter}')
    return text


def speak(text, lang, output):
    with tempfile.TemporaryDirectory() as d:
        wav = str(Path(d) / 'speech.wav')
        proc = subprocess.run(
            ['espeak-ng', '-v', lang, '-s', '130', '-w', wav, '--stdin'],
            input=text, text=True, encoding='utf-8', capture_output=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f'eSpeak NG failed ({lang}): {proc.stderr.strip()}')
        if not Path(wav).exists() or Path(wav).stat().st_size < 1000:
            raise RuntimeError(f'Empty speech output ({lang})')
        subprocess.run(
            ['ffmpeg', '-y', '-loglevel', 'error', '-i', wav,
             '-c:a', 'libmp3lame', '-b:a', '96k', str(output)], check=True,
        )


def main():
    SITE.mkdir(parents=True, exist_ok=True)
    data = json.loads((ROOT / 'texts' / 'russian.json').read_text(encoding='utf-8'))
    playlist = []
    for chapter in PSALMS:
        hebrew = fetch_hebrew(chapter)
        ru = data[str(chapter)]
        entries = [
            ('he', 'иврит', HE_INTRO.format(chapter=chapter) + ' ' + hebrew),
            ('ru', 'русский', RU_INTRO.format(chapter=RU_CHAPTER[chapter]) + ' ' + ru),
        ]
        for lang, label, content in entries:
            name = f'psalm_{chapter}_{lang}.mp3'
            print('Creating:', name, flush=True)
            speak(content, lang, SITE / name)
            playlist.append({'file': name, 'chapter': chapter, 'language': label})
    (SITE / 'playlist.json').write_text(json.dumps(playlist, ensure_ascii=False, indent=2), encoding='utf-8')
    with tempfile.TemporaryDirectory() as d:
        paths = Path(d) / 'cycle_list.txt'
        paths.write_text(''.join(f"file '{(SITE / item['file']).resolve()}'\n" for item in playlist), encoding='utf-8')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(paths),
                        '-c:a', 'libmp3lame', '-b:a', '96k', str(SITE / 'cycle.mp3')], check=True)
    print('SUCCESS: six prayer tracks and cycle.mp3 generated', flush=True)


if __name__ == '__main__':
    main()
