"""课堂问题类型。个人工作台用相同的接口调用共享模型。"""
from dataclasses import dataclass


@dataclass
class Question:
    type: str
    instructions: str
    criteria: object


def Choice(*, instructions, criteria):
    return Question('choice', instructions, criteria)
