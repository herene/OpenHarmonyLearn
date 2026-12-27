"""课堂脚本的静态运行边界。发送和装包只调用 validate，不执行学员程序。"""
import ast

MAX_SOURCE_BYTES = 32 * 1024
MAX_NODES = 600
SCRIPT = 'control.py'

FIELDS = {'super', 'px4', 'origin_enu', 'position', 'velocity', 'acceleration'}
METHODS = {'get_sensor', 'subscribe', 'takeoff', 'set_goal', 'running', 'arrived',
           'land', 'get_trajectory_sample', 'execute', 'set_position', 'set_velocity',
           'set_acceleration', 'publish'}
ALLOWED = (ast.Expr, ast.Assign, ast.If, ast.IfExp, ast.Return, ast.Pass, ast.Break,
           ast.Continue, ast.While, ast.Name, ast.Load, ast.Store, ast.Call, ast.keyword,
           ast.Attribute, ast.Constant, ast.Tuple, ast.List, ast.Compare, ast.Is,
           ast.IsNot, ast.Eq, ast.NotEq, ast.UnaryOp, ast.Not, ast.BoolOp, ast.And, ast.Or)


def require(ok, node, hint):
    if not ok:
        raise ValueError(f"control.py 第 {getattr(node, 'lineno', '?')} 行，{hint}")


def method(node, name):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == name


def check_call(node, fn, allowed_calls, takeoffs):
    if isinstance(node.func, ast.Name):
        require(node.func.id in allowed_calls, node, '只可调用坐标转换或从 fly 调用辅助函数')
    else:
        require(isinstance(node.func, ast.Attribute), node, '请直接调用课堂方法')
        if method(node, 'takeoff'):
            require(fn.name == 'fly' and node in takeoffs, node, '请在 fly 循环前单独调用 takeoff')
        if method(node, 'execute'):
            require(fn.name != 'execute', node, 'execute 不能递归调用自己')
    require(all(k.arg == 'origin' for k in node.keywords), node, '只支持 origin 关键字参数')


def check_body(fn, helpers, loop):
    """只有 fly 有一个由框架推进的循环。辅助函数不可递归或互调。"""
    nodes = [n for stmt in fn.body for n in ast.walk(stmt)]
    calls = {n.func for n in nodes if isinstance(n, ast.Call)}
    takeoffs = {s.value for s in fn.body if isinstance(s, ast.Expr) and
                method(s.value, 'takeoff') and s.lineno < loop.lineno}
    allowed_calls = {'enu_to_ned'} | (helpers if fn.name == 'fly' else set())
    reserved = helpers | {'enu_to_ned', 'B', 'fly', 'execute', 'Drone', 'DroneBase'}
    for node in nodes:
        require(isinstance(node, ALLOWED), node, '请使用课堂接口、局部赋值和条件分支')
        if isinstance(node, ast.While):
            require(node is loop, node, '只保留模板中的 while drone.running()')
        elif isinstance(node, ast.Name):
            require(not node.id.startswith('__'), node, '请使用普通变量名')
            if isinstance(node.ctx, ast.Store):
                require(node.id not in reserved | {'drone'}, node, '请勿覆盖框架或函数名')
        elif isinstance(node, ast.Attribute):
            require(isinstance(node.ctx, ast.Load) and
                    node.attr in (METHODS if node in calls else FIELDS), node, '请使用公开的课堂接口')
        elif isinstance(node, ast.Call):
            check_call(node, fn, allowed_calls, takeoffs)
        elif isinstance(node, ast.Compare):
            if any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
                require(len(node.ops) == 1 and any(isinstance(v, ast.Constant)
                        for v in (node.left, node.comparators[0])), node, '请与 None 或布尔值比较')


def parse_script(source):
    if len(source) > MAX_SOURCE_BYTES:
        raise ValueError('control.py 超出课堂文件大小限制')
    try:
        tree = ast.parse(source.decode('utf-8-sig'), filename=SCRIPT)
        if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
            raise ValueError('请简化课堂脚本')
        compile(tree, SCRIPT, 'exec')  # 同时检查 continue、return 的位置
    except UnicodeDecodeError as exc:
        raise ValueError('请将 control.py 保存为 UTF-8') from exc
    except SyntaxError as exc:
        raise ValueError(f'control.py 第 {exc.lineno} 行语法错误，{exc.msg}') from exc
    except RecursionError as exc:
        raise ValueError('control.py 表达式嵌套过深，请拆开书写') from exc
    return tree


def entry_points(tree):
    """仅检查模块结构与函数入口，函数体由 check_body 单独处理。"""
    body = tree.body[1:] if ast.get_docstring(tree) is not None else tree.body
    header = ast.parse('from stage2.drone_sdk import DroneBase, enu_to_ned\nB = (-37.57, 231.76, 6.0)')
    if len(body) < 4 or any(ast.dump(a) != ast.dump(b) for a, b in zip(body, header.body)):
        raise ValueError('请保留模板的 SDK 导入和固定目标 B')
    functions = []
    cls = None
    for item in body[2:]:
        if isinstance(item, ast.FunctionDef):
            functions.append(item)
        elif isinstance(item, ast.ClassDef) and cls is None:
            cls = item
        else:
            require(False, item, '模板只支持 Drone 类、fly 和普通辅助函数')
    if cls is None:
        raise ValueError('请保留模板中的 Drone 类')
    require(cls.name == 'Drone' and not cls.keywords and not cls.decorator_list
            and not getattr(cls, 'type_params', ()) and len(cls.bases) == 1
            and isinstance(cls.bases[0], ast.Name) and cls.bases[0].id == 'DroneBase'
            and len(cls.body) == 1 and isinstance(cls.body[0], ast.FunctionDef)
            and cls.body[0].name == 'execute', cls, '请保留模板中的 Drone 和 execute')
    functions.append(cls.body[0])
    names = {f.name for f in functions}
    helpers = names - {'fly', 'execute'}
    require(len(names) == len(functions) and 'fly' in names
            and not helpers.intersection({'B', 'enu_to_ned', 'Drone', 'DroneBase', 'drone'})
            and all(not n.startswith('__') for n in helpers), cls, '请保留 fly，辅助函数不能重名')
    for fn in functions:
        args = fn.args
        ordinary = not (fn.decorator_list or fn.returns or getattr(fn, 'type_params', ())
                        or args.vararg or args.kwarg or args.posonlyargs or args.kwonlyargs or args.defaults)
        require(ordinary and all(not arg.annotation and arg.arg not in names | {'B', 'enu_to_ned'}
                                 for arg in args.args),
                fn, '函数只支持普通位置参数，请勿覆盖函数名')
    fly = next(f for f in functions if f.name == 'fly')
    require([a.arg for a in fly.args.args] == ['drone'] and len(cls.body[0].args.args) == 2,
            fly, '请保留 fly(drone) 和 execute(self, cmd)')
    loops = [s for s in fly.body if isinstance(s, ast.While)]
    require(len(loops) == 1 and ast.dump(loops[0].test) == ast.dump(ast.parse('drone.running()', mode='eval').body),
            fly, '请保留模板中的 while drone.running()')
    return functions, helpers, fly, loops[0]


def validate(source):
    """工作站和笔记本都只解析脚本，禁止在部署时导入个人文件。"""
    tree = parse_script(source)
    functions, helpers, fly, loop = entry_points(tree)
    for fn in functions:
        check_body(fn, helpers, loop)
    return tree, fly, loop


def insert_waits(fly, loop):
    """暂停在起飞后和每轮循环入口。保留原行号，异常能指回 control.py。"""
    statements = []
    for stmt in fly.body:
        statements.append(stmt)
        if isinstance(stmt, ast.Expr) and method(stmt.value, 'takeoff'):
            statements.append(ast.copy_location(ast.Expr(ast.Yield()), stmt))
    fly.body = statements
    loop.body.insert(0, ast.copy_location(ast.Expr(ast.Yield()), loop))


def program(source, base, convert, *, cooperative=False):
    """只在板端和开发回放中执行已校验的同一棵树，注入运行包自带的 SDK。"""
    tree, fly, loop = validate(source)
    tree.body = [stmt for stmt in tree.body if not isinstance(stmt, ast.ImportFrom)]
    if cooperative:
        insert_waits(fly, loop)
    scope = {
        'DroneBase': base,
        'enu_to_ned': convert,
        '__name__': 'control',
        '__builtins__': {'__build_class__': __build_class__},
    }
    exec(compile(ast.fix_missing_locations(tree), SCRIPT, 'exec'), scope)
    return scope['Drone'], scope['fly']
