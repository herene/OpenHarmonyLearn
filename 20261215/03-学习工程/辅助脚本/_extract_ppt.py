# -*- coding: utf-8 -*-
import sys
from pptx import Presentation
from pathlib import Path

path = str(Path(__file__).resolve().parents[2] / "01-课件" / "周二智能体编程实践-Day2-原理与项目实训.pptx")
prs = Presentation(path)
print(f"Total slides: {len(prs.slides)}")

def dump_range(start, end):
    for idx in range(start, end + 1):
        slide = prs.slides[idx - 1]
        print(f"\n===== Slide {idx} =====")
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = "".join(run.text for run in para.runs)
                    if text.strip():
                        print(text)
            if getattr(shape, "has_table", False) and shape.has_table:
                print("[TABLE]")
                for row in shape.table.rows:
                    print(" | ".join(c.text for c in row.cells))

        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text
            if notes.strip():
                print(f"[NOTES]: {notes}")

if __name__ == "__main__":
    a, b = int(sys.argv[1]), int(sys.argv[2])
    dump_range(a, b)
