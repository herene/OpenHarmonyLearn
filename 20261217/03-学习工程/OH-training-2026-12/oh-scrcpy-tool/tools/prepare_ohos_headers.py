"""Fetch the pinned OH 6.1 internal headers needed by the native SDK build.

Headers retain their upstream licenses. Downloads are cached under build/ and
never modify the SDK. The manifest records the exact commit and file hashes.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import urllib.request

REVISIONS = {
    'window_window_manager': '2d504b0c0be7c233e767f24b4f07452a809d47bc',
    'multimodalinput_input': 'c25655019c7f581112f86eaff2be2d68794e1ad9',
    'multimedia_image_framework': '52ada0907b3a338c7b615d835560b3ca70ecaef9',
    'commonlibrary_c_utils': '7c84a35dbe2844ec9bf5375611f16a1251fa2ae0',
    'graphic_graphic_surface': 'dcdad6b454c2509370043ddcd89e170020c5bf2b',
    'communication_ipc': '6529ed90ac05eb0a0f0a746989772b14d16a8243',
    'startup_init': '08addb7868567eed729072efa93b59380366cf22',
    'graphic_graphic_2d': 'e1bc9bf3348dd08685912c3a91615e47694105bc',
    'commonlibrary_memory_utils': '21888edb7db7accc80eb15a2313128d4ce87b940',
    'third_party_skia': '943d6c30d3d728e2f8feb267649880ea3fd9188b',
}
ROOT = Path(__file__).resolve().parents[1]


def download(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


def prepare(sdk):
    output = ROOT / 'build/ohos-headers'
    output.mkdir(parents=True, exist_ok=True)
    entries = []
    for repo, rev in REVISIONS.items():
        cache = output / (repo + '.json')
        if not cache.exists():
            cache.write_bytes(download(f'https://api.github.com/repos/openharmony/{repo}/git/trees/{rev}?recursive=1'))
        for item in json.loads(cache.read_text(encoding='utf8'))['tree']:
            path = item['path']
            if path.endswith(('.h', '.hpp')) and not any(p in path.split('/') for p in ('test', 'tests', 'previewer', 'mock', 'mocks')):
                entries.append((repo, path))
    public_root = sdk / 'sysroot/usr/include'
    public = {p.relative_to(public_root).as_posix() for p in public_root.rglob('*.h')}
    for directory in ('multimedia/player_framework', 'native_window', 'native_buffer'):
        public.update(p.name for p in (public_root / directory).glob('*.h'))
    required = {'display_manager.h', 'screen_manager.h', 'screen_info.h', 'pixel_map.h',
                'input_manager.h', 'key_event.h', 'pointer_event.h', 'parameters.h'}
    done, missing, manifest = set(), set(), []

    def fetch(entry):
        repo, path = entry
        target = output / repo / path
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(download(f'https://raw.githubusercontent.com/openharmony/{repo}/{REVISIONS[repo]}/{path}'))
        data = target.read_bytes()
        return target, data

    while required:
        selected = []
        for name in sorted(required - done):
            done.add(name)
            if name in public:
                continue
            candidates = [e for e in entries if e[1].endswith('/' + name) or e[1] == name]
            candidates.sort(key=lambda e: ('interfaces/' not in e[1], 'innerkits/' not in e[1], len(e[1])))
            if candidates:
                selected.append(candidates[0])
            else:
                missing.add(name)
        required = set()
        with ThreadPoolExecutor(max_workers=8) as pool:
            for target, data in pool.map(fetch, selected):
                manifest.append({'file': target.relative_to(output).as_posix(), 'sha256': hashlib.sha256(data).hexdigest()})
                for inc in re.findall(rb'^\s*#\s*include\s*["<]([^">]+)[">]', data, re.M):
                    name = inc.decode()
                    if name.endswith(('.h', '.hpp')) and name not in done:
                        required.add(name)
        print(f'Fetched {len(manifest)} headers', flush=True)
    report = {'revisions': REVISIONS, 'files': manifest, 'unresolved_includes': sorted(missing)}
    (output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    print('Unresolved (including platform/optional headers):', ', '.join(sorted(missing)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True, help='Native SDK directory')
    prepare(parser.parse_args().sdk.resolve())
