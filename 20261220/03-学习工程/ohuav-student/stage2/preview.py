"""旧版节点接线的本地预览。只解析节点初始化与 connect 声明，不加载或执行学员代码。"""
import argparse
import ast
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import webbrowser

ROOT = Path(__file__).resolve().parent
NODES = {
    'mission': ('/airsim_waypoint_task', '任务管理'),
    'control': ('/super_px4_bridge', '控制桥'),
    'lidar': ('/airsim_lidar', '点云配准'),
    'planner': ('/planning/super/fsm_node', 'SUPER 规划器'),
}
# 各节点公开的接口。这里只描述单个端口，不包含接线关系。
# 输出口另有真实发布话题，供工作台发现在线订阅者。
PORTS = {
    'mission': {
        'status_in': ('控制状态', 'String'),
        'odom_in': ('里程计', 'Odometry'),
        'goal_out': ('任务目标', 'PoseStamped', '/stage2/uav1/goal'),
        'command_out': ('任务指令', 'String', '/stage2/uav1/command'),
    },
    'control': {
        'goal_in': ('任务目标', 'PoseStamped'),
        'command_in': ('任务指令', 'String'),
        'cloud_in': ('配准点云', 'PointCloud2'),
        'pos_cmd_in': ('位置指令', 'PositionCommand'),
        'status_out': ('控制状态', 'String', '/stage2/uav1/status'),
        'odom_out': ('里程计', 'Odometry', '/lidar_slam/odom'),
        'goal_out': ('规划目标', 'PoseStamped', '/planning/super/goal_pose'),
    },
    'lidar': {
        'odom_in': ('里程计', 'Odometry'),
        'cloud_out': ('配准点云', 'PointCloud2', '/cloud_registered'),
    },
    'planner': {
        'odom_in': ('里程计', 'Odometry'),
        'cloud_in': ('配准点云', 'PointCloud2'),
        'goal_in': ('规划目标', 'PoseStamped'),
        'pos_cmd_out': ('位置指令', 'PositionCommand', '/planning/super/pos_cmd'),
    },
}


def endpoint(expr, suffix):
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        role, port = expr.value.id, expr.attr
        if port.endswith(suffix) and port in PORTS.get(role, {}):
            return role, port
    raise ValueError('请按「节点.输出口, 节点.输入口」填写，核对端口名和方向')


def graph(path=ROOT/'manage.py'):
    nodes = [dict(id=k, name=name, label=label, ports=PORTS[k]) for k, (name, label) in NODES.items()]
    links, errors = [], []
    try:
        source = path if isinstance(path, bytes) else path.read_bytes()
        tree = ast.parse(source.decode('utf-8-sig'))
        funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'assemble']
        if len(funcs) != 1:
            raise ValueError('请保留 assemble 函数和四个节点初始化')
        body = funcs[0].body
        for i, (role, (name, _)) in enumerate(NODES.items()):
            expected = ast.parse(f"{role} = Node({name!r})").body[0]
            if i >= len(body) or ast.dump(body[i]) != ast.dump(expected):
                raise ValueError(f'请保留 {role} 的初始化语句')
        for stmt in body[len(NODES):]:
            try:
                call = stmt.value if isinstance(stmt, ast.Expr) else None
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                        and call.func.id == 'connect' and len(call.args) == 2 and not call.keywords):
                    raise ValueError('每行只写一次 connect(输出端口, 输入端口)')
                src, out = endpoint(call.args[0], '_out')
                dst, inp = endpoint(call.args[1], '_in')
                a, b = PORTS[src][out][1], PORTS[dst][inp][1]
                links.append(dict(source=src, output=out, target=dst, port=inp, line=stmt.lineno))
                if a != b:
                    raise ValueError(f'消息类型不同，{a} → {b}')
            except ValueError as exc:
                errors.append(f'第 {stmt.lineno} 行，{exc}')
    except SyntaxError as exc:
        errors.append(f'manage.py 第 {exc.lineno} 行语法错误，请检查缩进、逗号和括号。')
    except (OSError, RecursionError):
        errors.append('暂时无法读取 manage.py，请检查文件后保存。')
    except ValueError as exc:
        errors.append(str(exc))
    return dict(nodes=nodes, links=links, error='。'.join(errors))


def validate(source):
    result = graph(source)
    if result['error']:
        raise ValueError(result['error'])


class Handler(BaseHTTPRequestHandler):
    assets = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'),
              '/app.js': ('app.js', 'text/javascript')}

    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
            return self.send_error(403)
        path = self.path.partition('?')[0]
        if path == '/target.png':
            content = (ROOT/'preview/super-wiring.png').read_bytes()
            mime = 'image/png'
        elif path == '/api/graph':
            content = json.dumps(graph(), ensure_ascii=False).encode()
            mime = 'application/json'
        elif path in self.assets:
            name, mime = self.assets[path]
            content = (ROOT/'preview'/name).read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'节点图已就绪，请在本机浏览器打开 {url}  保存 manage.py 后自动刷新。Ctrl+C 退出。', flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
