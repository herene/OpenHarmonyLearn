"""笔记本 · 只上传本人两份作业，在个人工作台组装快照、运行和回收报告。"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import uuid

from common import ROOT, connection, entry, remote_path, student_id, workspace_command, read_env

SESSION = ROOT/'artifacts/stage4-pc/session.json'
EXERCISES = ('stage4/student/policy.py', 'stage4/student/orchestrator.py')
LESSON = ('stage4/tasks/pickup-small.json',)


def read_source(name):
    path = ROOT/name
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f'请保留已有作业，对照学员仓的 main 分支核对缺失或异常的文件 {name}。')
    return path.read_bytes()


def submission():
    files = {name: read_source(name) for name in EXERCISES}
    return dict(version=1,
                files={name: data.decode('utf-8') for name, data in files.items()},
                hashes={name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
                lesson={name: hashlib.sha256(read_source(name).replace(b'\r\n', b'\n')).hexdigest()
                        for name in LESSON})


def ssh(command, payload=None):
    options, target = connection()
    return subprocess.run(['ssh', *options, target, workspace_command(command)], input=payload).returncode


def server_command(session, action, extra=()):
    return shlex.join(['python3', session['release']+'/stage4/pc.py', action,
        '--server-root', session['server_root'], '--user', session['user'], '--group', session['group'],
        '--state-dir', session['state_dir'], *extra])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session',type=Path,default=SESSION,help='选择以前部署保存的会话索引（通常无需指定）')
    subs = parser.add_subparsers(dest='action',required=True)
    subs.add_parser('init', help='检查练习文件是否完整，保留已有作业')
    deploy = subs.add_parser('deploy',help='上传两份作业并校验工作站快照')
    deploy.add_argument('--server-root',help=argparse.SUPPRESS)
    deploy.add_argument('--state-dir',help=argparse.SUPPRESS)
    subs.add_parser('check',help='检查依赖、学员接口与共享会话文件，不请求模型')
    run = subs.add_parser('run',help='在 PC 执行 Agent；需先协调共享飞机使用权')
    run.add_argument('--loop',choices=('small','dual'),default='small')
    run.add_argument('--policy',choices=('student',),default='student',help=argparse.SUPPRESS)
    run.add_argument('--orchestrator',choices=('student',),default='student',help=argparse.SUPPRESS)
    run.add_argument('--dino-min-score', type=float, help='仅小循环，本轮候选框最低分数（0.35–1，默认 0.7）')
    run.add_argument('--budget',type=int,default=10)
    run.add_argument('--timeout',type=float,default=180)
    dashboard = subs.add_parser('dashboard', help='在笔记本打开本次部署的只读面板')
    dashboard.add_argument('--port', type=int, default=8191)
    subs.add_parser('status',help='查看教师共享现场，不请求模型')
    logs = subs.add_parser('logs',help='下载本快照的个人运行报告')
    logs.add_argument('--output',type=Path)
    args = parser.parse_args(argv)
    if args.action == 'run' and args.dino_min_score is not None:
        if args.loop != 'small' or not 0.35 <= args.dino_min_score <= 1:
            parser.error('--dino-min-score 只用于小循环，范围为 0.35–1')
    if args.action == 'init':
        for name in EXERCISES:
            read_source(name)
            print(f'保留已有练习：{name}')
        return 0
    user = student_id()
    group = read_env().get('GROUP_ID', '')
    if group not in tuple('12345678') or not re.fullmatch('student[0-9]{2,3}', user):
        raise ValueError('请核对笔记本 config/student.yaml 的 group 和 id')
    if args.action == 'deploy':
        root = f'/home/{user}/work'
        state = '/run/uav/stage4'
        if args.server_root not in (None, root) or args.state_dir not in (None, state):
            raise ValueError('课程部署只使用本人 ~/work 和本组共享状态目录')
        payload = submission()
        release_id = uuid.uuid4().hex
        command = shlex.join(['python3', '-I', 'stage4/deploy.py', user, group, release_id])
        code = ssh(command, json.dumps(payload, ensure_ascii=False).encode('utf-8'))
        if code:
            return code
        session = dict(server_root=root, state_dir=state, user=user, group=group,
                       release='artifacts/stage4-pc/releases/'+release_id,
                       source_hashes=payload['hashes'], lesson=payload['lesson'])
        args.session.parent.mkdir(parents=True, exist_ok=True)
        # Keep older sessions available to download reports after a new deployment.
        data = json.dumps(session, indent=2)+'\n'
        (args.session.parent/(release_id+'.json')).write_text(data, encoding='utf-8')
        args.session.write_text(data, encoding='utf-8')
        print('PC 源码快照已部署 · 已提交 policy.py 和 orchestrator.py。')
        return 0
    if not args.session.is_file():
        raise ValueError('请先 deploy 当前作业')
    session = json.loads(args.session.read_text(encoding='utf-8'))
    if (session['user'],session['group']) != (user,group):
        raise ValueError('身份已变化，请重新 deploy')
    if args.action == 'run':
        current = submission()
        if current['hashes'] != session.get('source_hashes') or current['lesson'] != session.get('lesson'):
            raise ValueError('本地源码已变化，请重新 deploy 后再运行，避免执行旧的学员代码')
    if args.action == 'dashboard':
        from stage4.framework.webui import monitor
        options, host = connection()
        script = session['release']+'/stage4/framework/webui.py'
        remote = workspace_command(shlex.join(['python3', script, '--stream']))
        return monitor(['ssh', *options, host, remote], args.port)
    if args.action == 'logs':
        destination = args.output or args.session.parent/('reports-'+PurePosixPath(session['release']).name)
        if destination.exists(): raise ValueError('日志下载目录已存在，请用 --output 指定新目录')
        destination.parent.mkdir(parents=True,exist_ok=True)
        options,target = connection(scp=True)
        return subprocess.call(['scp',*options,'-r',target+':'+remote_path(session['release']+'/reports'),str(destination.resolve())])
    extra = []
    if args.action == 'run':
        extra += ['--orchestrator',args.orchestrator]
        if args.dino_min_score is not None:
            extra += ['--dino-min-score', str(args.dino_min_score)]
        extra += ['--loop',args.loop,'--policy',args.policy,'--budget',str(args.budget),'--timeout',str(args.timeout)]
    return ssh(server_command(session,args.action,extra))


if __name__ == '__main__': raise SystemExit(entry(main))
