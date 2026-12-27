"""Stage 1 本地静态检查。只读取源码，不执行作业，也不依赖 ROS 或 OpenHarmony SDK。"""
import ast
import re

FILES = ('controller.ets', 'flight.py')


def _extract_ets_function(text, name):
    """提取 export function <name>(...) { ... } 的函数体及行号。"""
    pattern = re.compile(rf'export\s+function\s+{re.escape(name)}\s*\(')
    match = pattern.search(text)
    if not match:
        return None, None
    lineno = text.count('\n', 0, match.start()) + 1
    brace_start = text.find('{', match.end())
    if brace_start == -1:
        return lineno, ''
    depth = 0
    for idx in range(brace_start, len(text)):
        ch = text[idx]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return lineno, text[brace_start:idx + 1]
    return lineno, None


def _check_controller_ets(text):
    name = 'controller.ets'
    # 前 3 项为核心必做；shapeAxis 为可选手感调优（仅核对函数仍在且语法闭合）
    for task in ('mapSticks', 'buttonCommand', 'encodeInputPacket', 'shapeAxis'):
        lineno, body = _extract_ets_function(text, task)
        if lineno is None:
            yield f'{name} · 缺少 export function {task}()，请保留原函数名和签名'
            continue
        where = f'{name}:{lineno} · {task}()'
        if body is None:
            yield f'{where} 大括号未闭合，请检查语法'
            continue
        if re.search(r'throw\s+new\s+Error\s*\(\s*[\'"].*(TODO|请补全|NotImplemented)', body):
            yield f'{where} 仍有未完成的占位异常'
            continue
        if task == 'mapSticks':
            for ident in ('leftX', 'leftY', 'rightX', 'rightY'):
                if ident not in body:
                    yield f'{where} 未用到摇杆参数 {ident}'
                    break
            else:
                if 'return' not in body:
                    yield f'{where} 缺少四轴数组返回'
        elif task == 'buttonCommand':
            missing = [tok for tok in ('connect', 'disconnect', 'takeoff', 'land')
                       if f"'{tok}'" not in body and f'"{tok}"' not in body]
            if missing:
                yield f'{where} 请补全命令分支：{", ".join(missing)}'
        elif task == 'encodeInputPacket':
            if 'JSON.stringify' not in body or ('input' not in body or 'axes' not in body):
                yield f'{where} 请使用 JSON.stringify 返回含 type="input" 与 axes 的报文'
        elif task == 'shapeAxis':
            if 'return' not in body:
                yield f'{where} 缺少返回值'


def exercise_issues(name, tree):
    """检查 flight.py 顶部的核心函数，不判断计算结果或真实通信。"""
    top = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for task in ('parse_teleop_packet', 'axes_to_px4_control', 'create_control_publisher', 'publish_control_msg'):
        fn = top.get(task)
        if fn is None:
            yield f'{name} · 缺少顶层函数 {task}()，请保留原函数名和签名'
            continue
        where = f'{name}:{fn.lineno} · {task}()'
        nodes = list(ast.walk(fn))
        if any(isinstance(n, ast.Name) and n.id == 'NotImplementedError' for n in nodes):
            yield f'{where} 仍有 NotImplementedError'
            continue
        assigned = {n.attr for n in nodes if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)}
        calls = {n.func.attr for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        literals = {n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        if task == 'parse_teleop_packet':
            if not {'command', 'cmd', 'input', 'axes'} <= literals:
                yield f'{where} 请补全 command 按钮指令和 input 四轴报文的解析与校验'
        elif task == 'axes_to_px4_control':
            missing = {'pitch', 'roll', 'throttle', 'yaw'} - assigned
            if missing:
                yield f'{where} 缺少 PX4 轴赋值：{", ".join(sorted(missing))}'
        elif task == 'create_control_publisher':
            if 'create_publisher' not in calls:
                yield f'{where} 请通过 node.create_publisher 创建飞控控制发布器'
        elif task == 'publish_control_msg':
            if 'publish' not in calls:
                yield f'{where} 请调用发布器的 publish() 发送控制消息'


def checked_files(root):
    files, issues = {}, []
    for name in FILES:
        path = root / 'stage1' / name
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            raise ValueError(f'缺少正常的 stage1/{name}，请核对作业文件和同步结果')
        text = path.read_bytes().decode('utf-8-sig')
        if name.endswith('.py'):
            try:
                compile(text, str(path), 'exec')
                tree = ast.parse(text)
            except SyntaxError as exc:
                issues.append(f'stage1/{name} 第 {exc.lineno} 行 · {exc.msg}')
                continue
            issues.extend(exercise_issues(name, tree))
        else:
            issues.extend(_check_controller_ets(text))
        files[name] = text
    if issues:
        raise ValueError('作业检查未通过：\n' + '\n'.join(issues))
    return files
