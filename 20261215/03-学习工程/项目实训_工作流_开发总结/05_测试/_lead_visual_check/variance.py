from PIL import Image
import numpy as np, glob, os
for f in glob.glob(r"F:\work\OpenHarmony\20261215\03-学习工程\项目实训_工作流_开发总结\05_测试\_lead_visual_check\预览_*.png"):
    a = np.asarray(Image.open(f).convert("RGB")).astype(float)
    print(os.path.basename(f), a.shape, "std", round(float(a.std()),2), "unique", len(np.unique(a.reshape(-1,3), axis=0)))
