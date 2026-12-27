"""不加载 ROS 的练习源码检查，供笔记本部署及板端启动使用。"""

import sys as _layout_sys
from pathlib import Path as _LayoutPath
_layout_root = _LayoutPath(__file__).resolve().parents[2]
if str(_layout_root) not in _layout_sys.path:
    _layout_sys.path.insert(0, str(_layout_root))

import ast
from pathlib import Path


def check_control(path):
    path = Path(path)
    return check_source(path.read_text(encoding='utf-8-sig'), path)


def selected_policy(tree):
    functions = {node.name:node for node in tree.body if isinstance(node,ast.FunctionDef)}
    main = functions.get('main')
    selections = [node.value.id for node in (main.body if main else [])
                  if isinstance(node,ast.Assign) and isinstance(node.value,ast.Name)
                  and any(isinstance(t,ast.Name) and t.id=='flight_policy' for t in node.targets)]
    if selections:
        if len(selections)!=1 or selections[0] not in ('stable_fly','hush_fly','async_fly'):
            raise ValueError('control.py 请选择三种飞法之一')
        if selections[0] not in functions: raise ValueError('control.py 缺少选中的飞法')
        return functions[selections[0]]
    return None


def check_source(source, path):
    tree = ast.parse(source, filename=str(path))
    checked = selected_policy(tree) or tree
    missing = [node.lineno for node in ast.walk(checked)
               if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
               and isinstance(node.exc.func, ast.Name)
               and node.exc.func.id == 'NotImplementedError']
    if missing:
        raise ValueError('请先补全 ' + path.name + ' 的练习：行 ' + ', '.join(map(str, missing)))
    return tree
