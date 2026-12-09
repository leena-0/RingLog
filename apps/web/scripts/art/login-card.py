"""
로그인 입장 카드 틀 그림의 회색 바탕을 지워 투명 webp로 만든다.

    python3 -I login-card.py <원본.png>   # -> public/art/ringlog-v1/login-card.webp (941x847)

화면에서는 9칸 나누기(border-image)로 쓴다: 위 279px(현판·담쟁이), 아래 223px(버섯·링링이)는 그대로,
그 사이 띠(점선 23px x 15번)만 세로로 반복한다. 그림을 바꾸면 globals.css .login-card 숫자도 맞춘다.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage
src = Image.open(sys.argv[1]).convert("RGB")
a = np.asarray(src).astype(float)
H, W, _ = a.shape
mx, mn = a.max(2), a.min(2)
sat = (mx - mn) / np.maximum(mx, 1)
# 회색 바탕 + 틀 둘레의 따뜻한 빛 번짐. 장식(풀·꽃·버섯·링링이)은 채도가 높거나 밝다
bgish = ((sat < .22) & (mx < 185)) | ((sat < .44) & (mx < 210) & (mn > 78))
lab, _ = ndimage.label(bgish)
edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])); edge = edge[edge > 0]
bg = np.isin(lab, edge)
fg = ~bg
fg = ndimage.binary_opening(fg, iterations=2)
l2, n2 = ndimage.label(fg)
sizes = ndimage.sum(fg, l2, range(1, n2 + 1))
fg = np.isin(l2, 1 + np.flatnonzero(sizes > 250))  # 틀과 떨어진 꽃도 남긴다
fg = ndimage.binary_fill_holes(fg)
fg = ndimage.binary_erosion(fg, iterations=1)
m = Image.fromarray((fg * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))
out = src.convert("RGBA"); out.putalpha(m)
out = out.crop(out.getbbox())
dest = Path(__file__).resolve().parents[2] / "public/art/ringlog-v1/login-card.webp"
out.save(dest, quality=92, method=6)
print(dest, out.size)
