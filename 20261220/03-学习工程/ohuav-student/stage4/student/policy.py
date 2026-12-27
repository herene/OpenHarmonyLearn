"""4.2 · 设计 Jev 每一步要回答的选择题。4.3 会继续调用这个函数。"""
from stage4.framework.decision_client import Choice, Question


def decide(context: dict) -> Question:
    """返回 Choice(instructions=问题, criteria={动作名: 适用条件, ...})。

    框架把当前观测连同你的问题发给 Jev。每一步，Jev 从可用选项中选一个动作。
    """
    stage = context["stage"]                 # goal、allowed_skills、completion_criteria
    observed = context["observed"]           # target_visible、tracking、target_candidates
    feedback = context["execution_health"]  # no_tracking_for_s、latest_goal_errors

    criteria = {
        "brake": "前方有障碍，或无法确认能否安全移动，先停住。",
        # TODO 1 照着 brake 的例子写动作的适用条件。留空就跳过。
        # BEGIN ANSWER options
        "scan_yaw": "起飞后还没找到目标，原地转向搜索。",
        "reacquire": "刚才还在跟踪，目标短暂被遮挡，保持位置等它重新出现。",
        "approach_target": "已确认目标，但距离还远，先接近目标。",
        "hold_course": "跟踪稳定，按当前阶段要求保持与目标的相对位置。",
        # END ANSWER
    }

    # TODO 2 用一句话问 Jev 下一步该怎么做。
    # BEGIN ANSWER decide
    instructions = "根据当前阶段的目标、最新观测和执行反馈，下一步最适合做什么？"
    # END ANSWER

    # 下面不用改。只保留当前阶段允许、且你填了说明的动作。每个阶段至少需要两项。
    options = {}
    for action in stage["allowed_skills"]:
        if criteria.get(action):
            options[action] = criteria[action]
    return Choice(instructions=instructions, criteria=options)
