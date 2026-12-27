"""Tkinter dashboard that plays both REAL DINO annotated videos side-by-side.

Used for an actual desktop screen recording (ffmpeg gdigrab) of the result.
Run with miniconda python (tkinter, cv2, Pillow.ImageTk).
"""
import argparse
import time
import tkinter as tk
from pathlib import Path
import cv2
from PIL import Image, ImageTk

BG = "#07111d"
CARD = "#102334"
TEXT = "#eaf2fa"
MUTED = "#9bb4cb"
GREEN = "#62ef9f"
ORANGE = "#ff8a55"
WHITE = "#e5e5e5"


class Dashboard:
    def __init__(self, root, rootdir, seconds):
        self.root = root
        self.seconds = seconds
        self.t0 = time.time()
        self.root.configure(bg=BG)
        self.root.overrideredirect(True)
        # Tk logical pixels are scaled 1.5x on this 2560x1600 display, so a
        # 1280x720 logical window covers exactly 1920x1080 physical pixels.
        self.root.geometry("1280x720+0+0")
        self.root.attributes("-topmost", True)
        self.root.lift()

        # Header
        tk.Label(root, text="SimFire  |  REAL edge results: YOLOv5s (search) + GroundingDINO (fire)", font=("Segoe UI", 28, "bold"),
                 fg=TEXT, bg=BG).place(x=16, y=8)

        self.feeds = [
            {"dir": rootdir / "search_feed", "color": GREEN, "title": "search_feed.mp4  ·  YOLOv5s PERSON",
             "sub": "A-board RK3588 NPU · 42 / 100 samples · 9.8 – 19.8 s", "video": "search_feed_yolo_annotated.mp4"},
            {"dir": rootdir / "fire_feed", "color": ORANGE, "title": "fire_feed.mp4  ·  FIRE + SMOKE",
             "sub": "D-board XH2A NPU · fire 75 / 75 · smoke 75 / 75 samples · 0.0 – 14.8 s", "video": "fire_feed_annotated.mp4"},
        ]
        self.labels = []
        self.caps = []
        for i, feed in enumerate(self.feeds):
            x = 16 + i * 650
            lab = tk.Label(root, bg="black", highlightthickness=2, highlightbackground=feed["color"])
            lab.place(x=x, y=64, width=598, height=336)
            self.labels.append(lab)
            cap = cv2.VideoCapture(str(feed["dir"] / feed["video"]))
            self.caps.append(cap)
            tk.Label(root, text=feed["title"], font=("Segoe UI", 18, "bold"), fg=feed["color"], bg=BG,
                     anchor="w").place(x=x + 3, y=405)
            tk.Label(root, text=feed["sub"], font=("Segoe UI", 13), fg=MUTED, bg=BG, anchor="w").place(x=x + 3, y=434)

        cards = [
            ("01 / SEARCH · YOLOv5s", GREEN,
             "COCO YOLOv5s RKNN\nDetected:  42 of 100 samples\nTime:  9.8 s – 19.8 s\nConfidence:  0.16 – 0.88\n mean conf  0.47\nSquare zoom 192→640 (×3.3)"),
            ("02 / FIRE · FIRE + SMOKE", ORANGE,
             "Prompt:  fire. thick smoke.\nFire:  75 / 75 samples\n    mean conf  0.46\nSmoke:  75 / 75 samples\n    mean conf  0.61\nFull span  0.0 – 14.8 s"),
            ("REAL EDGE MODELS", "#6fd5ff",
             "A board RK3588 · YOLOv5s RKNN\nD board XH2A · DINO-tiny-360p\nYOLO ≈ 32 ms / DINO ≈ 223 ms\n5 fps sampled → 30 fps playback\nNo cloud · no PyTorch"),
            ("ANNOTATED PLAYBACK", "#c6b6ff",
             "Boxes = actual DINO outputs\nGreen: person   Orange: fire\nWhite: smoke\nReal 1920×1080 source videos\n2D only — no 3D coords for real video"),
        ]
        for i, (title, color, body) in enumerate(cards):
            x = 16 + i * 312
            frame = tk.Frame(root, bg=CARD, highlightthickness=1, highlightbackground="#22384d")
            frame.place(x=x, y=463, width=296, height=220)
            tk.Label(frame, text=title, font=("Segoe UI", 14, "bold"), fg=color, bg=CARD, anchor="w").place(x=10, y=7)
            tk.Label(frame, text=body, font=("Segoe UI", 12), fg=TEXT, bg=CARD, justify="left", anchor="nw").place(x=10, y=35)

        tk.Label(root, text="REAL YOLO + DINO DETECTION  ·  1080p SOURCE  ·  RECORDED RESULT PLAYBACK  ·  no box = no output above threshold",
                 font=("Segoe UI", 11), fg=MUTED, bg=BG).place(x=16, y=695)
        self.root.after(120, self.tick)

    def tick(self):
        if time.time() - self.t0 > self.seconds:
            for c in self.caps:
                c.release()
            self.root.destroy()
            return
        for i, cap in enumerate(self.caps):
            ok, frame = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
            if ok:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                img = Image.fromarray(rgb).resize((598, 336), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                self.labels[i].configure(image=photo)
                self.labels[i].image = photo
        self.root.after(33, self.tick)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootdir", default=str(Path(__file__).resolve().parent.parent / "real_runs"))
    ap.add_argument("--seconds", type=float, default=26.0)
    args = ap.parse_args()
    root = tk.Tk()
    root.title("SimFire DINO real video results")
    Dashboard(root, Path(args.rootdir), args.seconds)
    root.mainloop()


if __name__ == "__main__":
    main()
