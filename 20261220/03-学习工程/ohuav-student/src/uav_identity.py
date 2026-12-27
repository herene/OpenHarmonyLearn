"""学员账号和板端工作目录。"""
import re

GROUP_IDS = tuple(str(number) for number in range(1, 9))
STUDENT_ID_PATTERN = re.compile(r'student0[1-8]')


def board_workspace(user, stage):
    if not STUDENT_ID_PATTERN.fullmatch(user) or not re.fullmatch(r'stage[1-4]', stage):
        raise ValueError('Invalid board workspace identity or stage')
    return f'/data/local/workspace/students/{user}/{stage}'
