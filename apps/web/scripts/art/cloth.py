"""people.png에서 옷 영역만 흰색으로 남긴 people-cloth.png를 만든다. 옷 색은 이 영역에만 입힌다.

사용: python3 -I cloth.py [폴더]   (people.png가 있는 폴더. 결과도 같은 폴더에 저장)
- 베이지 옷과 피부색이 비슷해 색만으로는 나뉘지 않으므로, 사람마다 옷 윤곽(POLYS)을 직접 정했다.
- 윤곽 안에서도 가방·끈·부츠 같은 진한 갈색은 뺀다.
- people.png를 바꾸면 POLYS를 다시 맞춰야 한다. 좌표는 칸(512x512) 기준.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "public/art/ringlog-v1"

# 여자1, 여자2, 남자1, 남자2의 옷 윤곽
POLYS = [
    [(232, 226), (284, 226), (312, 246), (334, 262), (340, 300), (334, 316), (318, 318), (330, 370), (335, 400), (326, 420), (290, 420), (272, 408), (256, 420), (216, 420), (200, 395), (198, 370), (212, 318), (200, 316), (194, 300), (198, 268), (214, 246)],
    [(236, 226), (290, 226), (302, 236), (322, 262), (336, 300), (338, 322), (326, 330), (316, 312), (340, 380), (345, 405), (335, 418), (195, 418), (170, 405), (176, 380), (200, 312), (190, 330), (176, 322), (178, 300), (194, 262), (214, 236)],
    [(238, 222), (282, 222), (312, 236), (328, 262), (336, 290), (322, 298), (318, 340), (318, 400), (306, 412), (262, 408), (258, 400), (250, 412), (212, 412), (198, 395), (200, 345), (204, 312), (186, 305), (186, 285), (196, 250), (214, 236)],
    [(230, 218), (298, 218), (320, 240), (332, 262), (334, 290), (312, 296), (312, 320), (322, 330), (324, 385), (318, 398), (278, 398), (262, 385), (248, 398), (200, 398), (195, 385), (200, 330), (210, 318), (210, 296), (186, 292), (186, 262), (200, 240)],
]
# 옷 위에 얹힌 손 (x0, y0, x1, y1)
CUTS = [[], [], [(258, 298, 304, 330)], []]


def main(folder: Path) -> None:
    rgba = np.array(Image.open(folder / "people.png").convert("RGBA")).astype(float) / 255
    r, g, b, alpha = rgba[..., 0], rgba[..., 1], rgba[..., 2], rgba[..., 3]
    hi, lo = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    d = hi - lo + 1e-6
    hue = np.where(hi == r, ((g - b) / d) % 6, np.where(hi == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    sat = d / (hi + 1e-6)
    brown = ndimage.binary_opening(((hue < 45) & (sat > 0.38) & (hi < 0.72)) | (hi < 0.3), iterations=1)

    shape = Image.new("L", (2048, 512), 0)
    draw = ImageDraw.Draw(shape)
    for i, poly in enumerate(POLYS):
        draw.polygon([(x + i * 512, y) for x, y in poly], fill=255)
        for x0, y0, x1, y1 in CUTS[i]:
            draw.rectangle([x0 + i * 512, y0, x1 + i * 512, y1], fill=0)
    cloth = (np.array(shape) > 0) & (alpha > 0.5) & ~brown
    soft = np.array(Image.fromarray((cloth * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.0)))
    mask = Image.new("RGBA", (2048, 512), (255, 255, 255, 0))
    mask.putalpha(Image.fromarray(np.minimum(soft, (alpha * 255).astype("uint8"))))
    mask.save(folder / "people-cloth.png")
    print(f"저장: {folder / 'people-cloth.png'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DIR)
