"""Scripts, style sheet and fonts under names that carry a hash of their content: assets/lib.3f9a1c2b7d.js.

Cloudflare Pages and GitHub Pages ignore a query, so `lib.js?v=<hash>` gets whatever file the latest deploy has, and a kept page would run
with another build's script. A hash in the file name gives every content its own address. A deploy replaces the whole site, so the build also
copies the files of earlier builds from the site that is live now (`keep_previous`). assets/manifest.json lists the builds whose files are there.
"""
import hashlib
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'site'
FOLDER = 'assets'
MANIFEST = 'manifest.json'
KEEP = 5  # earlier sets of files; a build that changes no script, style sheet or font adds none
BUDGET = 120  # seconds for all requests of keep_previous together: a slow host must not run the deploy job out of its time limit
TIMEOUT = 10  # seconds for one request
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


def _read(request, seconds):
    """The body of `request`, or TimeoutError after `seconds`. urllib's own timeout is for one wait on the socket, so a host that
    sends a little at a time is not stopped by it; the request therefore runs in a thread that is left behind when its time is up."""
    result = []

    def run():
        try:
            with urllib.request.urlopen(request, timeout=seconds) as response:
                result.append((response.read(), None))
        except Exception as error:
            result.append((None, error))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if not result:
        raise TimeoutError(f'no answer in {seconds:.0f} seconds')
    data, error = result[0]
    if error:
        raise error
    return data


def fetch(url, deadline=None, attempts=3):
    """The bytes at `url`, asked for until `deadline` (time.monotonic) at the latest. A missing file is not asked for again."""
    deadline = time.monotonic() + BUDGET if deadline is None else deadline
    if url.startswith('http'):
        url += f'?t={int(time.time())}'  # not a copy that the host's cache kept from the deploy before the last one
    request = urllib.request.Request(url, headers={'User-Agent': 'shortage-radar-build', 'Cache-Control': 'no-cache'})
    for attempt in range(1, attempts + 1):
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError('the time for earlier files is used up')
        try:
            return _read(request, min(TIMEOUT, left))
        except urllib.error.HTTPError as error:
            if error.code == 404 or attempt == attempts:
                raise
        except (OSError, http.client.HTTPException):
            if attempt == attempts:
                raise
        time.sleep(max(0, min(2 * attempt, deadline - time.monotonic())))


def keep_previous(site, base):
    """Add the files of up to KEEP earlier builds, taken from the live site at `base`, to what `publish` wrote.

    All requests together get BUDGET seconds. When that time is used up or the host fails, nothing more is asked for.
    Never fails the build: without the earlier files a kept page cannot load its scripts and shows the load error, which a reload fixes,
    while a failed build would hold back the day's data. A file is taken only when its content has the hash in its name."""
    folder = site / FOLDER
    current = json.loads((folder / MANIFEST).read_text(encoding='utf-8'))['builds'][0]
    deadline = time.monotonic() + BUDGET
    try:
        listed = json.loads(fetch(f'{base}{FOLDER}/{MANIFEST}', deadline))['builds']
        earlier = [[n for n in build if isinstance(n, str) and NAME.fullmatch(n)] for build in listed]
    except Exception as error:
        print(f'::warning::Earlier scripts and styles not kept, no list at {base}: {type(error).__name__}: {ascii(str(error))}')
        return
    builds = [current]
    stopped = False
    for build in earlier:
        if stopped or len(builds) > KEEP:
            break
        kept = []
        for name in build:
            file = folder / name
            if not file.is_file():
                try:
                    data = fetch(f'{base}{FOLDER}/{name}', deadline)
                    if digest(data) != NAME.fullmatch(name)[1]:
                        raise ValueError('content does not match the name')
                    file.write_bytes(data)
                except Exception as error:
                    print(f'::warning::Earlier file not kept: {name}: {type(error).__name__}: {ascii(str(error))}')
                    # One file that is missing or wrong says nothing about the others; anything else is the host failing.
                    if isinstance(error, ValueError) or isinstance(error, urllib.error.HTTPError) and error.code == 404:
                        continue
                    print('::warning::The live site is slow or down, no more earlier files are asked for')
                    stopped = True
                    break
            kept.append(name)
        if kept and not (stopped and set(kept) <= set(current)) and all(set(kept) != set(other) for other in builds):
            builds.append(kept)
    _write_manifest(folder, builds)
    print(f'assets: {len(builds[0])} files of this build, {len(builds) - 1} earlier builds kept')
