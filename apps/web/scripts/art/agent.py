"""
다리 달린 링링이 그림의 회색 바탕을 지워 투명 webp 두 장을 만든다.

    python3 -I agent.py <원본.png>
    # -> public/art/agent/agent-ringring.webp        (360px 폭, 로딩·안내 가이드·말풍선)
    # -> public/art/agent/agent-ringring-avatar.webp (96px 폭, 해결 노트 대화창)

원본(1024x1024)은 회색 얼룩 바탕 위에 링링이가 그려져 있다. 테두리와 이어진 채도 낮은 회색을
바탕으로 보고 지운다. 갈색 테두리 선이 몸을 감싸고 있어 몸 안(나이테 무늬)까지 번지지 않는다.
그 뒤 테두리 선 바깥에 남는 연한 베이지 번짐(halo)도 걷어 낸다.
오른쪽 아래 생성기 반짝이 표시는 바탕과 함께 잘려 나간다.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

OUT = Path(__file__).resolve().parents[2] / "public/art/agent"

src = Image.open(sys.argv[1]).convert("RGB")
a = np.asarray(src).astype(float)
H, W, _ = a.shape
mx, mn = a.max(2), a.min(2)
sat = (mx - mn) / np.maximum(mx, 1)
lum = a @ [0.299, 0.587, 0.114]

def from_border(passable):
    lab, _ = ndimage.label(passable)
    keep = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    return np.isin(lab, list(keep))

# 1) 바탕: 테두리와 이어진 회색(채도 낮음)
bg = from_border(sat < 0.22)
# 2) 번짐: 바탕에 닿아 있는 밝은 베이지. 어두운 테두리 선에서 멈춘다
light = lum > 165
bg = from_border(bg | (light & ndimage.binary_dilation(bg, iterations=14)))
# 3) 몸 = 바탕이 아닌 곳 중 가장 큰 덩어리(+잎), 안쪽 구멍은 메운다
body = ~bg
lab, n = ndimage.label(body)
sizes = ndimage.sum(body, lab, range(1, n + 1))
body = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s > 2000])
body = ndimage.binary_fill_holes(body)
body = ndimage.binary_opening(body, iterations=1)
# 4) 바깥 껍질 벗기기: 가장자리 픽셀이 진한 테두리 선(어둡고 색이 있는 갈색·초록)이 아니면
#    한 겹씩 걷어 낸다. 선에 닿으면 멈추므로 몸 안쪽은 그대로다.
outline = (lum < 150) & (sat > 0.3)
for _ in range(40):
    edge = body & ~ndimage.binary_erosion(body)
    peel = edge & ~outline
    if not peel.any():
        break
    body &= ~peel
body = ndimage.binary_fill_holes(body)
# 5) 선에 붙어 남은 회색 점(채도 낮은 가장자리)을 몇 겹 더 걷고, 작은 부스러기는 버린다
for _ in range(4):
    body &= ~(body & ~ndimage.binary_erosion(body) & (sat < 0.28))
lab, n = ndimage.label(body)
sizes = ndimage.sum(body, lab, range(1, n + 1))
body = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s > 2000])

alpha = ndimage.gaussian_filter(body.astype(float), 0.8)
alpha = np.clip((alpha - 0.15) / 0.7, 0, 1)
rgba = np.dstack([a, alpha * 255]).astype(np.uint8)
ys, xs = np.where(body)
pad = 6
box = (max(xs.min() - pad, 0), max(ys.min() - pad, 0), min(xs.max() + pad, W), min(ys.max() + pad, H))
img = Image.fromarray(rgba).crop(box)

for name, width in [("agent-ringring", 360), ("agent-ringring-avatar", 96)]:
    out = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
    out.save(OUT / f"{name}.webp", quality=92, method=6)
    print(name, out.size)
