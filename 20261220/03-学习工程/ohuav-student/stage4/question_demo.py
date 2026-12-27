from jev import ask_jev

options = ["给小林吃", "替小周留着", "先问小周"]

# 第一次提问
question = (
    "披萨只剩一块。小林还饿着，"
    "小周说「我马上回来，帮我留着」。怎么办？"
)
ask_jev(question, options)

# 第二次只改小周的消息，保留原来的选项
question = (
    "披萨只剩一块。小林还饿着，"
    "小周说「我已经吃饱了」。怎么办？"
)
ask_jev(question, options)
