"""使用工作站只读源码，在个人工作台构建 Stage 2 组件。"""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys

from common import connection, entry, execute, relative_path, remote_path, workspace_command, read_env
from src.uav_staging import Staging

ROOT = Path(__file__).resolve().parents[1]
COMPONENT_TASKS = ('stage2-common', 'stage2-super')


def component_task(name):
    if name not in COMPONENT_TASKS:
        raise ValueError('组件构建只适用于 Stage 2')
    component = name[len('stage2-'):]
    return dict(component=component, upload=(),
                shared_script='/workspace/classroom/stage2/robopi/compile/classroom_build.py',
                config='artifacts/robopi-stage2/board-config.local.json',
                artifact=f'artifacts/robopi-stage2/components/{component}/release.tar.gz')


def shared_build(args, task, config):
    command = ['python3', task['shared_script'], task['component'],
               '--config', config, '--jobs', str(args.jobs)]
    if args.clean:
        command.append('--clean')
    if args.preview:
        print('使用管理员只读源码，无需上传。远端命令：', shlex.join(command))
        print('远端产物（相对个人工作区）', task['artifact'])
        return 0
    if args.local:
        return subprocess.call(command, cwd=ROOT)
    options, target = connection()
    code = execute(['ssh', *options, target, workspace_command(shlex.join(command))])
    if code:
        return code
    code = finish_remote_build(args, task, *connection(scp=True))
    backend = task['component']
    if code == 0 and backend == 'super':
        print('写完并保存 stage2/control.py 后，在笔记本部署。')
        print('python stage2/sync.py')
    return code


def finish_remote_build(args, task, scp_options, scp_target):
    from src.uav_identity import STUDENT_ID_PATTERN
    if (STUDENT_ID_PATTERN.fullmatch(read_env().get('USER_ID', ''))
            and not getattr(args, 'download', False) and not args.output):
        print('构建完成，产物保留在容器个人目录：'+remote_path(task['artifact']))
        return 0
    destination = (args.output or ROOT / 'artifacts' / args.task / task.get('output_name','release.tar.gz')).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if task.get('component'):
        sys.path.insert(0, str(ROOT))
        from stage2.robopi.compile.package import verify_archive, install_archive
        with Staging('build-download') as temporary:
            partial = Path(temporary)/'release.tar.gz'
            code = execute(['scp', *scp_options, scp_target + ':' + remote_path(task['artifact']), str(partial)])
            if code:
                return code
            manifest = verify_archive(partial, task['component'])
            if task['component'] != 'common':
                install_archive(partial, ROOT/'artifacts/robopi-stage2/components', task['component'])
            partial.replace(destination)
        if task['component'] != 'common':
            with Staging('build-common') as temporary:
                common = Path(temporary)/'common.tar.gz'
                code = execute(['scp', *scp_options, scp_target + ':' + remote_path('artifacts/robopi-stage2/components/'+task['component']+'/common.tar.gz'), str(common)])
                if code:
                    return code
                install_archive(common, ROOT/'artifacts/robopi-stage2/components', 'common')
        print('构建完成，已校验组件 '+manifest['component']+' '+manifest['version']+'：'+str(destination))
        return 0
    code = execute(['scp', *scp_options, scp_target + ':' + remote_path(task['artifact']), str(destination)])
    if not code:
        print('构建完成，运行包：' + str(destination))
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=COMPONENT_TASKS, help='构建任务，如 stage2-super')
    parser.add_argument('--preview', action='store_true', help='离线显示 Stage 2 公共构建命令和个人产物路径')
    parser.add_argument('--local', action='store_true', help='在容器内本人的 ~/work 执行')
    parser.add_argument('--config', help='覆盖任务默认配置，相对个人工作区')
    parser.add_argument('--jobs', type=int, default=2)
    parser.add_argument('--output', type=Path, help='下载运行包路径，默认 artifacts/<task>/release.tar.gz，可覆盖')
    parser.add_argument('--download', action='store_true', help='将构建产物下载到笔记本；学员账号默认保留在容器内')
    parser.add_argument('--clean', action='store_true', help='传给阶段构建脚本，从空构建目录重建')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('jobs 必须为正数')
    if args.preview and (args.local or args.clean or args.download or args.output):
        parser.error('--preview 只用于 Stage 2 组件预览，不接受执行、清理或下载选项')
    task = component_task(args.task)
    config = relative_path(args.config or task['config'])
    if args.local:
        expected = Path.home() / 'work'
        if os.name != 'posix' or expected.is_symlink() or ROOT != expected.resolve():
            raise ValueError('请从容器内个人 ~/work 目录执行组件构建')
    return shared_build(args, task, config)


if __name__ == '__main__':
    raise SystemExit(entry(main))
