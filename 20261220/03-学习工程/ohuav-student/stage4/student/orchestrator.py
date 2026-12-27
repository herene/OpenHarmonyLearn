"""4.3 · 组织外层循环。每个阶段内部沿用 4.2 的 decide。"""
from stage4.framework.orchestration import BrainSession


def run(session: BrainSession) -> None:
    """在同一个 session 中推进任务，直到 session.finished。

    plan()            创建初始计划，只调用一次
    context()         查看当前计划和 current_index，可选
    execute()         执行当前阶段，返回报告
    review(report)    审核原始报告，返回决定
    route(decision)   根据原始决定推进、重做、修改或终止
    """
    # TODO 即使阶段报告是 done，也要交给外层审核。重做后阶段编号可能不变。
    # 规划、审核调用和报告保存由框架处理。不要自行修改下标或捕获终止信号。
    # BEGIN ANSWER run
    session.plan()
    while not session.finished:
        report = session.execute()
        decision = session.review(report)
        session.route(decision)
    # END ANSWER
