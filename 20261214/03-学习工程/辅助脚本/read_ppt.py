from pptx import Presentation
from pathlib import Path

path = str(Path(__file__).resolve().parents[2] / "01-课件" / "OpenHarmony_RoboPi_图解实操_v37.pptx")
prs = Presentation(path)
print(f"Total slides: {len(prs.slides)}\n")
for i, slide in enumerate(prs.slides, 1):
    print(f"===== Slide {i} =====")
    for shape in slide.shapes:
        if shape.has_text_frame:
            for para in shape.text_frame.paragraphs:
                text = "".join(run.text for run in para.runs)
                if text.strip():
                    print(text)
    # notes
    if slide.has_notes_slide:
        notes = slide.notes_slide.notes_text_frame.text
        if notes.strip():
            print(f"[NOTES]: {notes}")
    print()
