"""Scripts, style sheet and fonts under names that carry a hash of their content: assets/lib.3f9a1c2b7d.js.

Cloudflare Pages and GitHub Pages ignore a query, so `lib.js?v=<hash>` gets whatever file the latest deploy has, and a kept page would run
with another build's script. A hash in the file name gives every content its own address. A deploy replaces the whole site, so the build also
copies the files of earlier builds from the site that is live now (`keep_previous`). assets/manifest.json lists the builds whose files are there.
"""
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'site'
FOLDER = 'assets'
MANIFEST = 'manifest.json'
KEEP = 5  # earlier sets of files; a build that changes no script, style sheet or font adds none
NAME = re.compile(r'[a-z0-9-]+\.([0-9a-f]{10})\.(?:js|css|woff2)')
FONT_URL = re.compile(rb"url\('fonts/([a-z0-9-]+\.woff2)'\)")


def digest(data):
    return hashlib.sha256(data).hexdigest()[:10]


def content(name):
    """The bytes published for a source file. The style sheet names its fonts by their hashed names, which lie beside it."""
    data = (SOURCE / name).read_bytes()
    if name.endswith('.css'):
        data = FONT_URL.sub(lambda m: f"url('{hashed_name('fonts/' + m[1].decode())}')".encode(), data)
    return data


def hashed_name(name):
    stem, _, extension = Path(name).name.rpartition('.')
    return f'{stem}.{digest(content(name))}.{extension}'


def address(name):
    """The address of a source file from the site root."""
    return f'{FOLDER}/{hashed_name(name)}'


def sources():
    return sorted([p.name for p in SOURCE.glob('*.js')] + [p.name for p in SOURCE.glob('*.css')] + [f'fonts/{p.name}' for p in SOURCE.glob('fonts/*.woff2')])


def _write_manifest(folder, builds):
    (folder / MANIFEST).write_text(json.dumps({'builds': builds}, indent=1) + '\n', encoding='utf-8', newline='\n')


def publish(site):
    """Write this build's files into site/assets/, and nothing else."""
    folder = site / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        old.unlink()
    names = []
    for name in sources():
        names.append(hashed_name(name))
        (folder / names[-1]).write_bytes(content(name))
    _write_manifest(folder, [names])


def fetch(url, attempts=3):
    """The bytes at `url`. A missing file is not asked for again."""
    if url.startswith('http'):
        url += f'?t={int(time.time())}'  # not a copy that the host's cache kept from the deploy before the last one
    request = urllib.request.Request(url, headers={'User-Agent': 'shortage-radar-build', 'Cache-Control': 'no-cache'})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404 or attempt == attempts:
                raise
        except OSError:
            if attempt == attempts:
                raise
        time.sleep(2 * attempt)


def keep_previous(site, base):
    """Add the files of up to KEEP earlier builds, taken from the live site at `base`, to what `publish` wrote.

    Never fails the build: without the earlier files a kept page cannot load its scripts and shows the load error, which a reload fixes,
    while a failed build would hold back the day's data. A file is taken only when its content has the hash in its name."""
    folder = site / FOLDER
    current = json.loads((folder / MANIFEST).read_text(encoding='utf-8'))['builds'][0]
    try:
        listed = json.loads(fetch(f'{base}{FOLDER}/{MANIFEST}'))['builds']
        earlier = [[n for n in build if isinstance(n, str) and NAME.fullmatch(n)] for build in listed]
    except Exception as error:
        print(f'::warning::Earlier scripts and styles not kept, no list at {base}: {type(error).__name__}: {ascii(str(error))}')
        return
    builds = [current]
    for build in earlier:
        if len(builds) > KEEP:
            break
        kept = []
        for name in build:
            file = folder / name
            if not file.is_file():
                try:
                    data = fetch(f'{base}{FOLDER}/{name}')
                    if digest(data) != NAME.fullmatch(name)[1]:
                        raise ValueError('content does not match the name')
                    file.write_bytes(data)
                except Exception as error:
                    print(f'::warning::Earlier file not kept: {name}: {type(error).__name__}: {ascii(str(error))}')
                    continue
            kept.append(name)
        if kept and all(set(kept) != set(other) for other in builds):
            builds.append(kept)
    _write_manifest(folder, builds)
    print(f'assets: {len(builds[0])} files of this build, {len(builds) - 1} earlier builds kept')
