"""笔记本 · 将一张图片和提示词送到本人的工作台，保存可独立打开的标注图。"""
import argparse
import base64
import html
import json
import math
import mimetypes
from pathlib import Path
import subprocess
import sys
import uuid

from common import ROOT, connection, entry, student_id, workspace_command


def annotation(response, image, filename):
    w, h = response['width'], response['height']
    if not isinstance(w, int) or not isinstance(h, int) or w <= 0 or h <= 0:
        raise ValueError('检测响应 width/height 必须为正整数')
    mime = mimetypes.guess_type(filename)[0] or 'image/png'
    uri = f'data:{mime};base64,' + base64.b64encode(image).decode()
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
                f'<image width="{w}" height="{h}" href="{uri}" preserveAspectRatio="none"/>']
    for item in response['detections']:
        x1, y1, x2, y2 = item['box_xyxy']
        score = item['score']
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (x1, y1, x2, y2, score)):
            raise ValueError('box_xyxy 或 score 非有限数值')
        if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h and 0 <= score <= 1):
            raise ValueError('box_xyxy 或 score 超出响应坐标范围')
        label = html.escape(f'{item["label"]} {score:.3f}')
        size = max(12, min(32, round(w/28)))
        length = min(w, size*(len(label)*.62+1))
        left = min(x1, w-length)
        top = y1-size-6 if y1 >= size+6 else min(y2, max(0, h-size-6))
        elements.extend([
            f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" fill="#23e7bd" fill-opacity="0.28" stroke="#23e7bd" stroke-width="2"/>',
            f'<rect x="{left}" y="{top}" width="{length}" height="{size+6}" fill="#092f36" rx="3"/>',
            f'<text x="{left+4}" y="{top+size+1}" font-family="monospace" font-size="{size}" fill="white">{label}</text>'])
    return '\n'.join(elements + ['</svg>'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--prompt', required=True)
    parser.add_argument('--output', type=Path, help='新建的 .svg 文件路径')
    args = parser.parse_args()
    output = args.output or ROOT/'artifacts/stage4-dino'/('detection-'+uuid.uuid4().hex[:10]+'.svg')
    if output.suffix.lower() != '.svg' or output.exists():
        raise ValueError('请使用新的 .svg 输出文件名')
    if not args.prompt.strip() or len(args.prompt) > 4096:
        raise ValueError('请提供检测提示词，最长 4096 个字符')
    with args.image.open('rb') as stream:
        image = stream.read(3_000_001)
    if len(image) > 3_000_000:
        raise ValueError('请选择不超过 3 MB 的图片')
    if image.startswith(b'\x89PNG\r\n\x1a\n'):
        filename = 'input.png'
    elif image.startswith(b'\xff\xd8\xff'):
        filename = 'input.jpg'
    else:
        raise ValueError('请使用 PNG 或 JPEG 图片')
    request = dict(image=base64.b64encode(image).decode('ascii'), prompt=args.prompt)
    options, host = connection()
    command = workspace_command('python3 stage4/dino.py detect')
    process = subprocess.run(['ssh', *options, host, command], input=json.dumps(request).encode(),
                             stdout=subprocess.PIPE)
    if process.returncode:
        return process.returncode
    reply = json.loads(process.stdout)
    if reply['user'] != student_id():
        raise ValueError('检测结果与本人账号不一致')
    result = reply['result']
    svg = annotation(result, image, filename)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        stream.write(svg)
    print(f"{reply['user']} · {len(result['detections'])} 个检测框 · {reply['elapsed']:.2f} 秒")
    print('用浏览器打开结果图 · '+str(output.resolve()))
    return 0


if __name__ == '__main__':
    sys.exit(entry(main))
