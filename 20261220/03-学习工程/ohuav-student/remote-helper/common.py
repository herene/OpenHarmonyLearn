"""Windows/Linux 共用的 SSH 配置与进程调用。"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
import student_config
from src.uav_env import runtime_environment
from src.uav_identity import STUDENT_ID_PATTERN


def read_env():
    return student_config.load(ROOT)


def key_file(env):
    """Use the learner's configured key or their own OpenSSH settings."""
    value = (env.get('SSH_KEY') or '').strip()
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    if not path.is_file():
        raise ValueError(f'SSH_KEY file not found: {path}')
    return path


def connection_options(scp=False, env=None):
    env = read_env() if env is None else env
    host = env.get('REMOTE_HOST', '').strip()
    user = student_id(env)
    if not host or host.startswith('-') or not re.fullmatch(r'[A-Za-z0-9_.:\[\]-]+', host):
        raise ValueError('请核对 groups.json 的工作站地址')
    options = []
    port = env.get('REMOTE_PORT', '').strip()
    if port:
        if not port.isascii() or not port.isdigit() or not 1 <= int(port) <= 65535:
            raise ValueError('REMOTE_PORT 必须是 1–65535')
        options = ['-P' if scp else '-p', port]
    key = key_file(env)
    if key is not None:
        options += ['-i', str(key), '-o', 'IdentitiesOnly=yes']
    # scp 的 IPv6 地址必须加方括号。
    if scp and ':' in host and not host.startswith('['):
        host = '[' + host + ']'
    return options, user + '@' + host


ACCOUNT_CHECK = r'''import json,os,pathlib,pwd,re,shutil,subprocess
account=pwd.getpwuid(os.getuid())
user=account.pw_name
if not re.fullmatch(r'[a-z][a-z0-9_]{0,31}',user) or os.getuid()==0 or account.pw_dir!='/home/'+user:
 raise RuntimeError('unexpected remote account')
home=pathlib.Path(account.pw_dir);work=home/'work';share=pathlib.Path('/workspace/classroom')
if home.is_symlink() or work.is_symlink() or not work.is_dir() or not os.access(work,os.W_OK|os.X_OK):
 raise RuntimeError('personal work directory is unsafe or not writable')
if not share.is_dir() or not os.access(share,os.R_OK|os.X_OK) or os.access(share,os.W_OK):
 raise RuntimeError('public share is missing or writable')
others=[]
state=json.loads(pathlib.Path('/run/uav/runtime.json').read_text())
for name in state['students']:
 path=pathlib.Path('/home')/name
 if path.name!=user and (os.access(path,os.R_OK) or os.access(path,os.X_OK)):
  others.append(path.name)
if others: raise RuntimeError('other learner homes are accessible')
sock=pathlib.Path('/var/run/docker.sock')
if sock.exists():
 import socket
 probe=socket.socket(socket.AF_UNIX)
 try:
  probe.connect(str(sock))
 except PermissionError:
  pass
 else:
  raise RuntimeError('Docker socket is usable by the student')
 finally:
  probe.close()
report=dict(user=user,uid=os.getuid(),home=str(home),work=str(work),
 public_share_readonly=True,cross_home_denied=True,docker_socket_absent=True)
'''


def validate_account(report, expected):
    if not isinstance(report, dict) or report.get('user') != expected:
        raise ValueError('Remote report belongs to another account')
    if (report.get('home') != '/home/'+expected or report.get('work') != '/home/'+expected+'/work'
            or type(report.get('uid')) is not int or report['uid'] == 0):
        raise ValueError('Remote account/home report is invalid')
    for key in ('public_share_readonly', 'cross_home_denied', 'docker_socket_absent'):
        if report.get(key) is not True:
            raise ValueError('Remote isolation check failed: '+key)
    return report


ACCOUNT_GATE = r"""
import json, os, pathlib, pwd, sys
serial, user = sys.argv[1:]
if pwd.getpwuid(os.getuid()).pw_name != user:
    sys.exit(2)
registry = pathlib.Path('/run/uav/board-pairs.json')
if registry.exists():
    pair = json.loads(registry.read_text()).get(user)
    if pair and pair['serial'] != serial:
        sys.exit(42)
"""


def connection(scp=False, env=None, *, serial=None, require_ready=False):
    env = read_env() if env is None else env
    if require_ready:
        options, target, _, _ = checked_connection(env, serial=serial, scp=scp)
        return options, target
    options, target = connection_options(scp, env)
    # Cleanup and landing must remain available during a partial outage.
    if run_gate(env, serial, ACCOUNT_GATE + "print('ACCOUNT_OK')").strip() != 'ACCOUNT_OK':
        raise ValueError('无法核对学员编号，请检查 SSH 连接或联系教师')
    return options, target


def run_gate(env, serial, check):
    from enable_tcp import board_serial, valid_serial
    if serial is None:
        serial = board_serial()
    if not serial or not valid_serial(serial):
        raise ValueError('缺少本人板号，请在笔记本的学员仓按第 0.2 节操作，第 2 步会将板号保存到 config/local.json')
    user = env['USER_ID']
    ssh_options, host = connection_options(False, env)
    command = shlex.join(['python3', '-c', check, serial, user])
    try:
        result = subprocess.run(['ssh', *ssh_options, '-o', 'ConnectTimeout=10', '-o', 'PreferredAuthentications=publickey', host, command],
                                stdout=subprocess.PIPE, text=True, timeout=45)
    except subprocess.TimeoutExpired as error:
        raise ValueError('学员编号核对超时，请检查课程 PC 连接') from error
    if result.returncode == 42:
        raise ValueError(f'{user} 已由另一块开发板使用，已拒绝本次连接。请将 config/student.yaml 中的 id 修改为本人编号后重试。若编号正确，请联系教师。')
    if result.returncode == 255:
        raise ValueError('SSH 登录失败，请核对网络、主机指纹、个人端口和课堂密钥')
    if result.returncode:
        raise ValueError('工作站账号、隔离或运行参数检查失败，请联系管理员')
    return result.stdout


def checked_connection(env, *, scp=False, serial=None, allow_partial=False):
    """Check the account, board claim and current workstation state in one SSH call."""
    options, target = connection_options(scp, env)
    user = env['USER_ID']
    check = ACCOUNT_CHECK + ACCOUNT_GATE + "print(json.dumps([report, state]))"
    output = run_gate(env, serial, check)
    try:
        report, state = json.loads(output)
        validate_account(report, user)
        runtime = runtime_environment(state, env)
    except (TypeError, KeyError, ValueError, AttributeError) as exc:
        raise ValueError(f'接入未通过，请让管理员核对账号和运行参数。{exc}') from None
    if any(k in os.environ and os.environ[k] != v for k, v in runtime.items()):
        raise ValueError('终端中的 ROS 域或有线地址与管理员参数冲突，请在干净的终端重试')
    if state['status'] == 'partial' and not allow_partial:
        if (state.get('dhcp_status') != 'not_started'
                or state['students'][user].get('ssh_status') != 'running'):
            raise ValueError('工作站服务未全部就绪，请管理员检查后重试')
        print('当前仅开放 SSH，DHCP 和阶段服务尚未启动。', file=sys.stderr)
    return options, target, report, state


def student_id(env=None):
    env = read_env() if env is None else env
    value = env.get('USER_ID', '')
    if not STUDENT_ID_PATTERN.fullmatch(value):
        raise ValueError('请核对 config/student.yaml 中的学员编号')
    return value


def relative_path(value):
    if (not value or value.startswith(('/', '~'))
            or any(c in value for c in '\r\n\0\\:*?[]')
            or '..' in value.split('/')):
        raise ValueError('远端路径必须相对个人目录，不允许绝对路径、.. 或通配符')
    return value


def remote_path(value):
    return 'work/' + relative_path(value)


def workspace_command(command=None, *, env=None):
    identity = student_id(env)
    prefix = ('test ! -L "$HOME"/work && cd "$HOME"/work'
              + ' && export USER_ID=' + identity + ' REMOTE_ID=' + identity
              + ' REMOTE_WORKSPACE_ROOT=work && ')
    # 交互 shell 不使用 login 模式，避免重新加载登录配置后跳回 home。
    return prefix + ('exec "${SHELL:-/bin/sh}" -i' if command is None
                     else 'exec /bin/sh -c ' + shlex.quote(command))


def execute(argv):
    if not shutil.which(argv[0]):
        raise ValueError(f'找不到 {argv[0]}，请安装 OpenSSH 客户端并加入 PATH')
    return subprocess.call(argv)


def entry(main):
    try:
        return main()
    except (ValueError, OSError) as error:
        print(f'错误：{error}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


# Shared by task management and board startup inside the learner container.
STAGE2_CLIENT = r'''import json,os,pwd,sys,urllib.error,urllib.request
user=pwd.getpwuid(os.getuid()).pw_name
def submit(data):
 if user!=os.environ.get('UAV_EXPECT_USER', os.environ.get('USER_ID')):
  raise SystemExit('unexpected remote account')
 auth=json.loads(open('/run/uav/stage1/auth/'+user+'.json',encoding='utf-8').read())
 if auth.get('user')!=user or not auth.get('token') or not auth.get('url'):
  raise SystemExit('invalid Stage 1 credential file')
 url=auth['url'].rsplit('/v1/',1)[0]+'/v1/stage2'
 request=urllib.request.Request(url,data=json.dumps(data).encode(),method='POST',
  headers={'Content-Type':'application/json','Authorization':'Bearer '+auth['token']})
 try:
  with urllib.request.urlopen(request,timeout=620) as response:
   result=json.loads(response.read().decode())
 except urllib.error.HTTPError as error:
  result=json.loads(error.read().decode() or '{}')
  print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
  raise SystemExit(int(result.get('returncode') or 1))
 print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
 text=(result.get('stdout') or '')+(result.get('stderr') or '')
 if text.strip():
  print(text,end='' if text.endswith('\n') else '\n',flush=True)
 if result.get('returncode') != 0:
  raise SystemExit(1)
 return result

'''
