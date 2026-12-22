#!/usr/bin/env python3
"""Soundiiz backfill: Q-Top 1000 2025 + verified 2026 tracks; never THX TO YOU."""
import json
import os
import re
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ARCHIVE = 'https://www.hitdossier-online.nl/qmusic-be-q-top-1000-2025'
OUTPUT = Path('docs/qtop1000-aanvullen.json')
REPORT = Path('docs/qtop1000-aanvullen-status.json')
API_2026 = os.getenv('QTOP1000_2026_API_URL', '').strip()

def fetch(url):
    req = Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (compatible; QTop1000PersonalCollector/1.0)',
        'Accept': 'application/json,text/html'})
    with urlopen(req, timeout=35) as res:
        return res.read()

class Anchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = None
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.active = {'href': dict(attrs).get('href', ''), 'parts': []}
    def handle_data(self, data):
        if self.active is not None:
            self.active['parts'].append(data)
    def handle_endtag(self, tag):
        if tag == 'a' and self.active is not None:
            name = ' '.join(''.join(self.active['parts']).split())
            if name:
                self.links.append((self.active['href'], name))
            self.active = None

def archive_2025():
    p = Anchors()
    p.feed(fetch(ARCHIVE).decode('utf-8', 'replace'))
    songs = []
    for i, (url, artist) in enumerate(p.links[:-1]):
        nxt, title = p.links[i + 1]
        if ('open.spotify.com/' in url and '/playlist/' not in url and
                ('youtube.com/' in nxt or 'youtu.be/' in nxt)):
            songs.append({'title': title, 'artists': artist})
    if not 950 <= len(songs) <= 1050:
        raise ValueError(f'Archive format changed: only {len(songs)} pairs found.')
    return songs

def normalize(s):
    s = unicodedata.normalize('NFKC', s).casefold()
    return re.sub(r'[^\w]+', ' ', s.replace('&', ' and ').replace('feat.', ' featuring ')).strip()

def canonical(row):
    title = row.get('title') or row.get('name')
    artist = row.get('artist') or row.get('artists')
    if isinstance(artist, dict):
        artist = artist.get('name')
    if isinstance(artist, list):
        artist = ', '.join(x.get('name', '') if isinstance(x, dict) else str(x) for x in artist)
    if not isinstance(title, str) or not isinstance(artist, str):
        return None
    if not title.strip() or not artist.strip():
        return None
    return {'title': title.strip(), 'artists': artist.strip()}

def edition_2026():
    if not API_2026:
        return [], 'Nog niet actief: officiële Q-Top 1000 API voor 2026 onbekend'
    data = json.loads(fetch(API_2026))
    chart = str(data.get('list_name', '')).casefold().replace('-', ' ')
    year = str(data.get('edition_name', ''))
    if ('top 1000' not in chart and 'top1000' not in chart
            or 'thx' in chart or 'to you' in chart or year != '2026'):
        raise ValueError('Refusing wrong chart or year; never mix THX TO YOU with Q-Top 1000')
    songs = []
    tracks = data.get('tracks', [])
    for track in tracks:
        if not isinstance(track, dict):
            continue
        row = track.get('track', track)
        song = canonical(row) or canonical(track)
        if song:
            songs.append(song)
    if tracks and not songs:
        raise ValueError('Edition API returned tracks with no usable artist/title')
    return songs, 'Qmusic 2026 API actief'

def deduplicate(*groups):
    unique = {}
    for songs in groups:
        for track in songs:
            row = canonical(track)
            if row:
                unique.setdefault((normalize(row['title']), normalize(row['artists'])), row)
    return list(unique.values())

def main():
    old = json.loads(OUTPUT.read_text('utf-8')).get('tracklist', []) if OUTPUT.exists() else []
    try:
        archived = archive_2025()
        status_2025 = f'{len(archived)} vermeldingen uit 2025'
    except Exception as exc:
        if not old:
            raise RuntimeError(f'2025 archive unavailable; no existing data to preserve: {exc}') from exc
        archived = []
        status_2025 = f'Archive unavailable; preserved old data: {exc}'
    current, status_2026 = edition_2026()
    tracks = deduplicate(old, archived, current)
    if not tracks:
        raise ValueError('No verified tracks; refuse to overwrite existing files')
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    data = {
        'title': 'Qmusic – Q-Top 1000 aanvullen (2025 + 2026)',
        'description': 'Unieke Q-Top 1000 nummers voor Soundiiz Add-synchronisatie. Geen THX TO YOU.',
        'tracklist': tracks,
    }
    status = {
        '2025': status_2025, '2026': status_2026,
        'tracks': len(tracks), 'thx_to_you_included': False,
    }
    for path, obj in ((OUTPUT, data), (REPORT, status)):
        text = json.dumps(obj, ensure_ascii=False, indent=2) + '\n'
        if not path.exists() or path.read_text('utf-8') != text:
            path.write_text(text, encoding='utf-8')
    print(json.dumps(status, ensure_ascii=False))

if __name__ == '__main__':
    main()
