"""在学员容器中观察本组 ROS 2 图。只查询发现信息，不发送任务。"""
import argparse
import os
import re
import sys
import time
from collections import Counter

if __package__:
    from .preview import NODES, PORTS
else:
    from preview import NODES, PORTS


SCOPED = re.compile(r'/stage2/run_([a-f0-9]{32})/(command|status)')


def full_name(namespace, name):
    return namespace.rstrip("/") + "/" + name


def endpoints(infos):
    return {full_name(e.node_namespace, e.node_name) for e in infos}


def diagram(node, domain):
    counts = Counter(full_name(ns, name) for name, ns in node.get_node_names_and_namespaces())
    # 只接受同一轮中的命令和状态，避免把两个旧会话的端点拼成一次成功。
    runs = set()
    for topic, _ in node.get_topic_names_and_types():
        match = SCOPED.fullmatch(topic)
        if match:
            runs.add(match[1])
    run = next(iter(runs)) if len(runs) == 1 else None
    scope = run or ('发现多个轮次，请核对上一轮是否退出' if runs else '等待命令和状态话题')
    lines = [f"SUPER  ·  ROS 域 {domain}  ·  {time.strftime('%H:%M:%S')}  ·  Ctrl+C 退出",
             f"run ID：{scope}", ""]
    for name, _ in NODES.values():
        n = counts[name]
        status = "未发现" if not n else "已发现" if n == 1 else f"同名 × {n}"
        lines.append(f"  {status}   {name}")
    lines.append("")
    # 只读当前图，按实际发现的订阅者展开，不在学员仓保存预期接线表。
    roles = {name: role for role, (name, _) in NODES.items()}
    total = 0
    for role, ports in PORTS.items():
        for port, spec in ports.items():
            if not port.endswith('_out'):
                continue
            label, _, topic = spec
            if topic.endswith(('/command', '/status')):
                if not run:
                    continue
                topic = topic.replace('/uav1/', f'/run_{run}/')
            src = NODES[role][0]
            if counts[src] != 1 or src not in endpoints(node.get_publishers_info_by_topic(topic)):
                continue
            for dst in sorted(endpoints(node.get_subscriptions_info_by_topic(topic))):
                if dst in roles and counts[dst] == 1:
                    total += 1
                    lines.append(f"  {role}.{port} → {roles[dst]}  {label}  {spec[2]}")
    unique = sum(counts[name] == 1 for name, _ in NODES.values())
    lines.insert(2, f"节点唯一 {unique}/{len(NODES)}    已发现连接 {total}")
    lines.append("命令与状态按上方 run ID 发现，显示原话题名。端点可见不代表已有消息到达。")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="等待发现后只显示一次")
    args = parser.parse_args()
    domain = os.environ.get("ROS_DOMAIN_ID")
    if not domain:
        parser.error("请重新登录个人工作台，若仍缺少 ROS 环境请联系老师")
    try:
        import rclpy
    except ImportError:
        parser.error("无法加载 rclpy，请核对容器 Python 和 ROS 环境")
    rclpy.init(args=[])
    node = rclpy.create_node(f"stage2_observer_{os.getpid()}", enable_rosout=False,
                             start_parameter_services=False)
    try:
        if args.once:
            time.sleep(2)
        while rclpy.ok():
            frame = diagram(node, domain)
            clear = "\033[2J\033[H" if sys.stdout.isatty() and not args.once else ""
            print(clear + frame, flush=True)
            if args.once:
                break
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
