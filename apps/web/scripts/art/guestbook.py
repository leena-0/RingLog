"""
방명록 게시판 그림의 회색 바탕을 지워 투명 webp로 만든다.

    python3 -I guestbook.py <원본.png>   # -> public/art/ringlog-v1/guestbook-board.webp

원본(1024x1024)은 회색 얼룩 바탕 위에 게시판이 그려져 있다. 테두리와 이어진 회색 영역,
아치 밑·판 밑 틈을 씨앗으로 매끄러운 배경판을 만들고, 그와 색이 가까운 곳을 배경으로 본다.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage
src = Image.open(sys.argv[1]).convert("RGB")
a = np.asarray(src).astype(float).copy()
# 오른쪽 아래 반짝이 표시(그림 생성기 표시)를 옆 잔디로 덮는다
yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
spark = (yy - 902) ** 2 + (xx - 900) ** 2 < 27 ** 2
a[spark] = a[np.roll(spark, -58, axis=1)]
src = Image.fromarray(a.astype(np.uint8))
H, W, _ = a.shape
mx, mn = a.max(2), a.min(2)
sat = (mx - mn) / np.maximum(mx, 1)
low = (sat < 0.26) & (mx > 105) & (mx < 238)
lab, n = ndimage.label(low)
border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
GAPS = [(255, 365, 250, 770), (730, 870, 260, 770)]
seed = np.zeros((H, W), bool)
for i, sl in enumerate(ndimage.find_objects(lab), 1):
    y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
    inside_gap = any(y0 >= g[0] and y1 <= g[1] and x0 >= g[2] and x1 <= g[3] for g in GAPS)
    if i in border or inside_gap: seed |= lab == i
seed = ndimage.binary_erosion(seed, iterations=3)
# 매끄러운 배경판: 아는 배경 픽셀을 넓게 번지게
def plate(sigma):
    w = ndimage.gaussian_filter(seed.astype(float), sigma)
    return np.stack([ndimage.gaussian_filter(a[..., c] * seed, sigma) for c in range(3)], -1) / np.maximum(w, 1e-6)[..., None], w
p1, w1 = plate(12); p2, w2 = plate(60)
P = np.where((w1 > .05)[..., None], p1, p2)
d = np.sqrt(((a - P) ** 2).sum(2))
cand = d < 34
# 아치 밑 틈과 기둥 바깥은 더 넓게 배경으로 본다 (갈색 얼룩)
loose = np.zeros((H, W), bool)
loose[255:365, 250:770] = True
loose[:, :150] = True; loose[:, 870:] = True; loose[360:700, 780:870] = True; loose[360:700, 150:190] = True
cand |= loose & (d < 62) & (sat < .45)
# 배경 씨앗과 이어진 후보만 배경
lab2, _ = ndimage.label(cand | seed)
keep = np.unique(lab2[seed]); keep = keep[keep > 0]
bgm = np.isin(lab2, keep)
fg = ~bgm
fg = ndimage.binary_opening(fg, iterations=2)
lab3, n3 = ndimage.label(fg)
sizes = ndimage.sum(fg, lab3, range(1, n3 + 1))
fg = lab3 == (np.argmax(sizes) + 1)
# 판·아치 안쪽 작은 구멍은 메우되 틈(아치 밑·판 밑)은 그대로
holes = ndimage.binary_fill_holes(fg) & ~fg
hl, hn = ndimage.label(holes)
for i in range(1, hn + 1):
    if (hl == i).sum() < 400: fg |= hl == i
fg = ndimage.binary_erosion(fg, iterations=1)
m = Image.fromarray((fg * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))
out = src.convert("RGBA"); out.putalpha(m)
out = out.crop(out.getbbox())
out = out.resize((480, round(480 * out.height / out.width)), Image.LANCZOS)
dest = Path(__file__).resolve().parents[2] / "public/art/ringlog-v1/guestbook-board.webp"
out.save(dest, quality=90, method=6)
print(dest, out.size)
