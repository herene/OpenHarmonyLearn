"""在笔记本上写一道选择题，保存后运行 python stage4/question.py。"""
from jev import ask_jev


# 示例：先问怎么去洗车，再把“洗车”换成“问问洗车多少钱”。
# question = "我想去洗车，洗车店离我家只有 50 米。我该走过去还是开车去？"
# options = ["走过去", "开车去"]

# 在下面写你的问题和 2～16 个不同的选项。
# BEGIN ANSWER question
question = "我想去洗车，洗车店离我家只有 50 米。我该走过去还是开车去？"
options = ["走过去", "开车去"]
# END ANSWER

ask_jev(question, options)
