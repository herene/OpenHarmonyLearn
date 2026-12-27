"""Stage 3 调度练习；ROS、HTTP、轨迹和故障处理在 control_runtime 中。"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from stage3.framework.flight_tools import FlightTools


def do_fixed_prompt():
    return None


def do_custom_prompt():
    # 3.5：填写英文导航提示词，再在 main 中切换入口。
    # BEGIN ANSWER do_custom_prompt
    text = "The target is a round fountain with a dark sculpture in the center of a paved plaza."
    # END ANSWER
    return text


# 跳转到 FlightTools 看各方法的说明，或在支持 Python 补全的编辑器中输入 tools.
def stable_fly(tools: "FlightTools"):
    """框架会反复调用这个函数。每次只处理当前能做的事，不在这里循环等待。"""
    # TODO 1a · 发请求：什么时候可以拍下一组图？还没拿到图时怎么办？
    # TODO 1b · 用结果：模型返回后，还需要确认什么？用哪个时刻的位姿计算目标？
    # BEGIN ANSWER stable_fly
    if tools.stable() and not tools.pending():
        observation = tools.observe()
        if observation is not None:
            tools.infer_async(observation)
    if tools.stable() and tools.ready():
        result = tools.result()
        tools.execute(tools.action_to_goal(result['action'], tools.current_pose()))
    # END ANSWER


def hush_fly(tools: "FlightTools"):
    """选做 3.4：首次到位就观测推理；结果和稳定均满足后按当前位姿执行。"""
    # BEGIN ANSWER hush_fly
    if tools.arrived() and not tools.pending():
        observation = tools.observe()
        if observation is not None:
            tools.infer_async(observation)
    if tools.stable() and tools.ready():
        result = tools.result()
        tools.execute(tools.action_to_goal(result['action'], tools.current_pose()))
    # END ANSWER


def async_fly(tools: "FlightTools"):
    """选做 3.4：同样并行等待；以观测位姿解释动作。"""
    # BEGIN ANSWER async_fly
    if tools.arrived() and not tools.pending():
        observation = tools.observe()
        if observation is not None:
            tools.infer_async(observation)
    if tools.stable() and tools.ready():
        result = tools.result()
        tools.execute(tools.action_to_goal(result['action'], tools.observation_pose()))
    # END ANSWER


def main():
    prompt_text = do_custom_prompt()
    flight_policy = stable_fly  # 3.3 保持不变，3.4 再尝试其他策略。
    from stage3.framework.control_runtime import run
    run(prompt_text,flight_policy)


if __name__ == '__main__': main()
