"""Prepare the YOLOv5s square center-zoom inputs for search_feed.

Requires real_runs/search_feed/frames_5fps/frame_0000.jpg ... frame_0099.jpg
(produced by prepare_real_video.py). For each frame, crop the square
original-pixel region x=864..1056, y=444..636 (192x192, centered at 960,540)
and resize to 640x640. This keeps the tiny person in context and enlarges them
about 3.3x vs the full 1920x1080 frame. Output: real_runs/search_feed/yolo_sq192_640/.
"""
from pathlib import Path
from PIL import Image

SIDE = 192
LEFT = 960 - SIDE // 2
TOP = 540 - SIDE // 2


def main():
    root = Path(__file__).resolve().parent.parent
    src = root / "real_runs" / "search_feed" / "frames_5fps"
    out = root / "real_runs" / "search_feed" / "yolo_sq192_640"
    out.mkdir(parents=True, exist_ok=True)
    for k in range(100):
        im = Image.open(src / f"frame_{k:04d}.jpg").convert("RGB")
        crop = im.crop((LEFT, TOP, LEFT + SIDE, TOP + SIDE)).resize((640, 640), Image.Resampling.LANCZOS)
        crop.save(out / f"frame_{k:04d}.png", compress_level=3)
    print("YOLO_CROPS_DONE", len(list(out.glob("frame_*.png"))), "crops in", out)


if __name__ == "__main__":
    main()
