"""Build standalone C++ tests with the SDK and run on the selected OH board."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run_hdc(command, **kwargs):
    result = subprocess.run(command, check=True, capture_output=True, text=True, **kwargs)
    if '[Fail]' in result.stdout or '[Error]' in result.stdout:
        raise RuntimeError(result.stdout + result.stderr)
    return result


def main(args):
    sdk = args.sdk.resolve()
    output = ROOT / 'build/native-tests'
    output.mkdir(parents=True, exist_ok=True)
    clang = sdk / ('llvm/bin/clang++.exe' if sys.platform == 'win32' else 'llvm/bin/clang++')
    hdc = [str(args.hdc.resolve()), '-t', args.device]
    for name in ('pixel_copy_test', 'nv12_copy_test', 'nv12_simd_test', 'control_protocol_test'):
        binary = output / (name + '.bin')
        subprocess.run([str(clang), '--target=aarch64-linux-ohos', f'--sysroot={sdk}/sysroot',
            '-std=c++17', '-O3', '-static-libstdc++', '-I', str(ROOT/'server/include'),
            str(ROOT/f'tests/{name}.cpp'), '-o', str(binary)], check=True)
        remote = '/data/local/tmp/ohscrcpy_' + name + '.bin'
        run_hdc(hdc + ['file', 'send', str(binary), remote])
        actual_hash = run_hdc(hdc + ['shell', 'sha256sum', remote]).stdout.split()[0]
        if actual_hash != hashlib.sha256(binary.read_bytes()).hexdigest():
            raise RuntimeError('Device test executable does not match this build: ' + name)
        result = run_hdc(hdc + ['shell', f'chmod 755 {remote} && {remote}; result=$?; echo TEST_EXIT=$result'],
                         timeout=30)
        print(name, result.stdout, result.stderr, flush=True)
        if 'TEST_EXIT=0' not in result.stdout:
            raise SystemExit(1)
        run_hdc(hdc + ['shell','rm','-f',remote])


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk',type=Path,required=True)
    parser.add_argument('--hdc',type=Path,required=True)
    parser.add_argument('--device',required=True)
    main(parser.parse_args())
