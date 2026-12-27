"""笔记本只按语法树检查提示词，不加载模型或执行控制代码。"""
import ast
from pathlib import Path

from stage3.framework.contracts import format_navigation_prompt


def read_control_prompt(path):
    """静态读取 main 选择的入口与文字，不导入/执行学生控制代码。"""
    return prompt_from_tree(ast.parse(Path(path).read_text(encoding='utf-8-sig')))


def prompt_from_tree(tree):
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    if 'main' not in functions:
        raise ValueError('control.py 需要 main() 中选择 Prompt 入口')
    selections = [n.value for n in functions['main'].body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == 'prompt_text' for t in n.targets)]
    if len(selections) != 1 or not isinstance(selections[0], ast.Call):
        raise ValueError('main() 需要一行 prompt_text = do_fixed_prompt() 或 do_custom_prompt()')
    call = selections[0]
    if (not isinstance(call.func, ast.Name) or call.args or call.keywords
            or call.func.id not in ('do_fixed_prompt', 'do_custom_prompt')):
        raise ValueError('请选择 do_fixed_prompt() 或 do_custom_prompt()')
    if call.func.id == 'do_fixed_prompt':
        return None
    function = functions.get('do_custom_prompt')
    if function is None:
        raise ValueError('缺少 do_custom_prompt()')
    values = [n.value for n in function.body if isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == 'text' for t in n.targets)]
    returns = [n for n in function.body if isinstance(n, ast.Return)]
    if (len(values) != 1 or len(returns) != 1 or not isinstance(returns[0].value, ast.Name)
            or returns[0].value.id != 'text'):
        raise ValueError('do_custom_prompt() 需要 text = "英文描述" 并 return text')
    text = ast.literal_eval(values[0])
    format_navigation_prompt(text)
    return text.strip()
