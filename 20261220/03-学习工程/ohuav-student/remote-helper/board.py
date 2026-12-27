"""用当前 SSH 账号的 Stage 0 配对，在容器内执行板端操作。"""
import argparse
import hashlib
import re
import shlex
import subprocess

from common import ROOT, connection, entry, execute, workspace_command

ACTIONS = {
    'stage2': ('deploy', 'start', 'stop'),
    'stage3': ('deploy', 'model', 'health', 'control'),
}
FOREGROUND = {'start', 'model', 'control'}

REMOTE = r'''
import json, os, pwd, py_compile, shlex, subprocess, sys
from pathlib import Path
from src.uav_hdc import owned_target, shell
from src.uav_identity import board_workspace, STUDENT_ID_PATTERN

stage, action, run, backend = sys.argv[1:5]
personal = sys.argv[5] if len(sys.argv) > 5 else ''
listing = '--list' in sys.argv[6:]
shared = '/workspace/classroom/stage2/deploy.py'

def verify_current(folder, target, expected):
    check = 'import hashlib; print(hashlib.sha256(open("current/control.py","rb").read()).hexdigest())'
    actual = shell(target, f'cd {folder} && python3 -B -c '+shlex.quote(check)).strip()
    if actual != expected:
        sys.exit('板端 control.py 与笔记本不一致，请重新执行个人部署')
    print('板端个人脚本一致，SHA-256 '+actual, flush=True)

user = pwd.getpwuid(os.getuid()).pw_name
if user != os.environ.get('USER_ID') or not STUDENT_ID_PATTERN.fullmatch(user):
    sys.exit('请核对登录账号和学员配置')
try:
    folder = shlex.quote(board_workspace(user, stage))
    if personal and action == 'deploy':
        import hashlib
        source = sys.stdin.buffer.read()
        if not source or hashlib.sha256(source).hexdigest() != personal:
            sys.exit('个人脚本传输不完整，已停止部署')
        cmd = ['python3', shared, '--classroom', '--control-stdin']
        if listing:
            cmd.append('--list')
        else:
            target = owned_target(user)
            cmd.extend(['--target', target])
        result = subprocess.run(cmd, input=source)
        if result.returncode:
            sys.exit(result.returncode)
        report = json.loads(Path('artifacts/robopi-stage2/deploy-manifest.json').read_text())
        if report.get('files', {}).get('control.py', {}).get('sha256') != personal:
            sys.exit('运行包中的 control.py 与笔记本不一致，请核对工作站部署工具')
        print('个人脚本已写入清单，SHA-256 '+personal, flush=True)
        if not listing:
            verify_current(folder, target, personal)
            print('个人工作台 · 进入本人 RoboPi')
            print(shlex.join(['hdc', '-t', target, 'shell']))
            print('RoboPi · 在板端提示符下启动 SUPER')
            print(f'cd {folder} && ./control start')
        sys.exit(0)
    target = owned_target(user)
    if action == 'stop':
        code = Path('/workspace/classroom/stage2/robopi/stop.py').read_text()
        script = f"""set -e
if [ ! -e {folder} ]; then echo '尚未部署 Stage 2'; exit 0; fi
cd {folder}
[ "$(pwd -P)" = {folder} ] || exit 1
release=$(readlink -f current)
. "$release/ros-domain.env"
. "$release/ros_env.sh"
export FASTRTPS_DEFAULT_PROFILES_FILE="$release/dds.xml"
python3 -B -c {shlex.quote(code)}"""
        print(shell(target, script, timeout=30))
        sys.exit(0)
    if action == 'deploy':
        if stage == 'stage2':
            cmd = ['python3', shared, '--classroom', '--backend', backend or 'super']
        else:
            cmd = ['python3', 'stage3/deploy.py']
            py_compile.compile('stage3/control.py', doraise=True)
            cmd.extend(['control', '--run', 'artifacts/stage3-bindings/'+run])
        cmd.extend(['--target', target])
    else:
        if stage == 'stage2' and action == 'start':
            check = 'import json; print(json.load(open("current/build-evidence.json"))["planning_backend"])'
            active = shell(target, f'cd {folder} && python3 -B -c ' + shlex.quote(check)).strip()
            if active != 'super':
                sys.exit('工作站使用 SUPER，请重新执行个人部署')
            if personal:
                verify_current(folder, target, personal)
        scripts = {
            'start': f'cd {folder} && exec sh start.sh',
            'model': 'exec python3 /data/local/workspace/stage3/start.py model',
            'health': 'curl --noproxy "*" http://127.0.0.1:8084/health',
            'control': f'exec python3 {folder}/start.py control',
        }
        cmd = ['hdc', '-t', target, 'shell', scripts[action]]
    os.execvp(cmd[0], cmd)
except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, py_compile.PyCompileError) as exc:
    sys.exit(str(exc))
'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--personal', action='store_true', help='使用本机 stage2/control.py 部署或核对后启动 SUPER')
    choice.add_argument('--backend', choices=('super',),
                        help='使用公共配置部署，跳过个人作业（SUPER）')
    parser.add_argument('--list', action='store_true', help='仅校验 Stage 2 组件，不操作设备')
    parser.add_argument('stage', choices=ACTIONS)
    parser.add_argument('action', help='Stage 2 支持 deploy、start、stop（仅调试，保留场景）')
    parser.add_argument('run', nargs='?', default='')
    args = parser.parse_args(argv)
    if args.backend and (args.stage != 'stage2' or args.action != 'deploy'):
        parser.error('--backend 仅用于 stage2 deploy')
    if args.list and (args.stage, args.action) != ('stage2', 'deploy'):
        parser.error('--list 仅用于 stage2 deploy')
    if args.action not in ACTIONS[args.stage]:
        parser.error('可选操作：' + ', '.join(ACTIONS[args.stage]))
    if (args.stage, args.action) == ('stage3', 'deploy'):
        if not re.fullmatch('[a-f0-9]{32}', args.run):
            parser.error('请提供本轮完整的 32 位运行编号')
    elif args.run:
        parser.error('此操作无需运行编号')
    source = None
    if args.personal:
        if args.stage != 'stage2' or args.action not in ('deploy', 'start'):
            parser.error('--personal 仅用于 stage2 deploy 或 start')
        from stage2.control_program import validate
        source = (ROOT/'stage2/control.py').read_bytes()
        validate(source)
    options, target = connection(require_ready=True)
    if args.personal:
        remote_args = ['python3', '-c', REMOTE, args.stage, args.action, '', '', hashlib.sha256(source).hexdigest()]
        if args.list:
            remote_args.append('--list')
        remote = shlex.join(remote_args)
        if args.action == 'deploy':
            return subprocess.run(['ssh', *options, '-T', target, workspace_command(remote)], input=source).returncode
    elif args.list:
        remote = shlex.join(['python3', '/workspace/classroom/stage2/deploy.py',
                             '--classroom', '--backend', args.backend or 'super', '--list'])
    else:
        remote = shlex.join(['python3', '-c', REMOTE, args.stage, args.action, args.run, args.backend or ''])
    tty = ['-t'] if args.action in FOREGROUND else []
    return execute(['ssh', *options, *tty, target, workspace_command(remote)])


if __name__ == '__main__':
    raise SystemExit(entry(main))
