"""Extract 5 fps samples from a real mp4 (OpenCV) and make 640x360 DINO inputs.

Run with miniconda python (has cv2):
  python prepare_real_video.py --video F:\work\video_prase\fire_feed.mp4 --out real_runs\fire_feed --fps 5
"""
import argparse
import json
from pathlib import Path
import cv2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=float, default=5.0)
    args = ap.parse_args()
    src = Path(args.video)
    out = Path(args.out)
    frames_dir = out / "frames_5fps"
    inputs_dir = out / "model_inputs_640x360"
    frames_dir.mkdir(parents=True, exist_ok=True)
    inputs_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    dur = n / fps
    step = fps / args.fps
    times = []
    t = 0.0
    while t < dur - 1e-6:
        times.append(t)
        t += 1.0 / args.fps
    rows = []
    for k, t in enumerate(times):
        idx = min(n - 1, int(round(t * fps)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            print("READ_FAIL", k, idx)
            continue
        orig_rel = f"frames_5fps/frame_{k:04d}.jpg"
        cv2.imwrite(str(out / orig_rel), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        small = cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(inputs_dir / f"frame_{k:04d}.jpg"), small, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        rows.append({"k": k, "source_frame": int(idx), "time_s": round(idx / fps, 4), "orig_frame": orig_rel,
                     "model_input": f"model_inputs_640x360/frame_{k:04d}.jpg", "orig_width": w, "orig_height": h})
    cap.release()
    meta = {"source": str(src), "fps": fps, "frames": n, "width": w, "height": h, "duration_s": dur,
            "sample_fps": args.fps, "sample_count": len(rows), "samples": rows}
    (out / "samples.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PREPARE_DONE", src.name, "samples", len(rows), "source", w, "x", h, "fps", fps, "dur", round(dur, 2))


if __name__ == "__main__":
    main()
