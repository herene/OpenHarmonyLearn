"""Build OH 6.1 arm64 server with a native SDK and libraries from the target board."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from prepare_ohos_headers import prepare, ROOT

PRIVATE_LIBS = ['libdm.z.so', 'libutils.z.so', 'libsurface.z.so',
                'libbegetutil.z.so', 'libmmi-client.z.so', 'libmmi-util.z.so',
                'libimage_native.z.so', 'libc++.so']


def run(args, **kw):
    result = subprocess.run([str(a) for a in args], check=True, capture_output=True, text=True, **kw)
    if '[Fail]' in result.stdout or '[Error]' in result.stdout:
        raise RuntimeError(result.stdout + result.stderr)
    print(result.stdout.strip())
    return result


def build(args):
    sdk = args.sdk.resolve()
    output = ROOT / 'build/device'
    libraries = ROOT / 'build/device-libs'
    output.mkdir(parents=True, exist_ok=True)
    libraries.mkdir(parents=True, exist_ok=True)
    if not (ROOT / 'build/ohos-headers/manifest.json').exists() or args.refresh_headers:
        prepare(sdk)
    if args.hdc and args.device:
        hdc = [args.hdc.resolve(), '-t', args.device]
        for name in PRIVATE_LIBS:
            destination = libraries / name
            if destination.exists() and not args.refresh_libs:
                continue
            candidates = [f'/system/lib64/{prefix}{name}' for prefix in ('', 'ndk/', 'platformsdk/', 'chipset-sdk-sp/', 'chipset-pub-sdk/')]
            found = None
            for path in candidates:
                p = subprocess.run([str(x) for x in hdc] + ['shell', 'ls', path], capture_output=True, text=True)
                if p.stdout.strip() == path:
                    found = path
                    break
            if found:
                run(hdc + ['file', 'recv', found, destination])
            else:
                raise RuntimeError('Target library not found: ' + name)
    clang = sdk / ('llvm/bin/clang++.exe' if sys.platform == 'win32' else 'llvm/bin/clang++')
    includes = [ROOT / 'server/include']
    includes += [sdk / ('sysroot/usr/include/' + directory) for directory in
                 ('multimedia/player_framework', 'native_window', 'native_buffer')]
    header_root = ROOT / 'build/ohos-headers'
    includes += sorted({parent for p in header_root.rglob('*.h') for parent in p.parents
                        if parent == header_root or header_root in parent.parents})
    flags = ['--target=aarch64-linux-ohos', f'--sysroot={sdk}/sysroot', '-std=c++17', '-O3',
             '-DOHOS_PLATFORM', '-DUSE_M133_SKIA', '-fPIC', '-fno-rtti', '-pthread', '-Wall', '-Wextra',
             '-Wno-unused-parameter', '-Wno-missing-field-initializers', '-g']
    flags += ['-include', str(ROOT / 'server/include/ohos_platform_abi.h')]
    for directory in includes:
        flags += ['-I', str(directory)]
    sources = list((ROOT / 'server/src').glob('*.cpp'))
    binary = args.output.resolve() if args.output else output / 'ohscrcpy_server'
    command = [clang, *flags, *sources, '-nostdlib++', '-L', libraries,
               *[f'-l:{name}' for name in PRIVATE_LIBS if (libraries / name).exists()],
               '-lnative_avscreen_capture', '-lnative_media_venc', '-lnative_media_codecbase',
               '-lnative_media_core', '-lnative_window', '-lnative_buffer', '-lpasteboard', '-ludmf',
               '-Wl,--allow-shlib-undefined', '-Wl,-z,relro,-z,now', '-o', binary]
    result = subprocess.run([str(x) for x in command])
    if result.returncode:
        raise SystemExit(result.returncode)
    manifest = {'binary': str(binary.relative_to(ROOT)), 'sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
                'sdk': json.loads((sdk / 'oh-uni-package.json').read_text()),
                'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
                'headers': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted((ROOT / 'server/include').glob('*.h'))},
                'upstream_headers_manifest_sha256': hashlib.sha256((header_root / 'manifest.json').read_bytes()).hexdigest(),
                'libraries': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in libraries.glob('*.so')}}
    (output / 'build-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf8')
    print('Built', binary, manifest['sha256'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--hdc', type=Path)
    parser.add_argument('--device')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--refresh-headers', action='store_true')
    parser.add_argument('--refresh-libs', action='store_true')
    build(parser.parse_args())
