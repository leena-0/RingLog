"""모자 6종 원본(투명 배경)을 사람마다 머리에 맞춰 hats-<사람>.png(2048x1024, 4칸x2줄)로 만든다.

사용: python3 -I hats.py <모자 원본.png> [폴더]   (people.png가 있는 폴더. 결과도 같은 폴더에 저장)
- 원본 배치: 위 줄 새싹·도토리·버섯, 아래 줄 구름·꽃잎·딸기. 작은 조각(반짝이 표시 등)은 버린다.
- 결과 칸 순서는 HATS(새싹, 도토리, 버섯, 구름, 꽃잎, 딸기). 앱은 사람 칸 위에 그대로 겹친다.
- 고른 모자가 곧 안전모라서 공사장에서도 같은 모자를 쓴다.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "public/art/ringlog-v1"
HATS = ["sprout", "acorn", "mushroom", "cloud", "blossom", "berry"]
# 사람별 머리: (가운데 x, 머리 꼭대기 y, 머리 폭, 턱 y). people.png 칸 기준
HEAD = {
    "girl1": (262, 83, 135, 232),
    "girl2": (257, 90, 132, 228),
    "boy1": (260, 69, 140, 217),
    "boy2": (253, 74, 132, 214),
}
# 모자별 (머리 폭 대비 모자 폭, 모자 아래 끝 높이: 꼭대기~턱 사이 비율, 가로 보정: 머리 폭 대비)
FIT = {
    "sprout": (1.28, 0.50, 0.0),
    "acorn": (1.32, 0.53, -0.04),
    "mushroom": (1.6, 0.49, 0.0),
    "cloud": (1.45, 0.50, 0.0),
    "berry": (1.42, 0.52, 0.02),
}
# 꽃잎은 얼굴을 감싸는 고리라서, 고리 안쪽 구멍을 얼굴에 맞춘다
BLOSSOM_HOLE_WIDTH = 1.02  # 머리 폭 대비 구멍 폭
BLOSSOM_CENTER = 0.5  # 구멍 가운데: 꼭대기~턱 사이 비율 (+6px)


def load_hats(src: Path) -> dict[str, Image.Image]:
    image = Image.open(src).convert("RGBA")
    solid = np.array(image)[..., 3] > 30
    labels, count = ndimage.label(solid)
    sizes = ndimage.sum(solid, labels, range(1, count + 1))
    boxes = ndimage.find_objects(labels)
    found = []
    for i, (box, size) in enumerate(zip(boxes, sizes)):
        if size < 5000:
            continue
        ys, xs = box
        crop = np.array(image.crop((xs.start, ys.start, xs.stop, ys.stop)))
        keep = ndimage.binary_dilation(labels[box] == i + 1, iterations=2)
        crop[..., 3] = np.where(keep, crop[..., 3], 0)
        found.append(((ys.start + ys.stop) / 2, (xs.start + xs.stop) / 2, Image.fromarray(crop)))
    if len(found) != 6:
        sys.exit(f"모자 6개를 찾지 못했어요 (찾은 조각 {len(found)}개)")
    # 위 줄 → 아래 줄, 각 줄은 왼쪽 → 오른쪽
    found.sort(key=lambda f: f[0])
    rows = sorted(found[:3], key=lambda f: f[1]) + sorted(found[3:], key=lambda f: f[1])
    order = ["sprout", "acorn", "mushroom", "cloud", "blossom", "berry"]
    return {name: img for name, (_, _, img) in zip(order, rows)}


def blossom_hole(img: Image.Image) -> tuple[int, int, int, int]:
    solid = np.array(img)[..., 3] > 30
    hole = ndimage.binary_fill_holes(solid) & ~solid
    labels, count = ndimage.label(hole)
    biggest = int(np.argmax(ndimage.sum(hole, labels, range(1, count + 1)))) + 1
    ys, xs = ndimage.find_objects(labels)[biggest - 1]
    return xs.start, ys.start, xs.stop, ys.stop


def place(person: str, hat: str, img: Image.Image) -> tuple[Image.Image, int, int]:
    cx, top, width, chin = HEAD[person]
    height = chin - top
    if hat == "blossom":
        x0, y0, x1, y1 = blossom_hole(img)
        scale = width * BLOSSOM_HOLE_WIDTH / (x1 - x0)
        sized = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
        return sized, round(cx - (x0 + x1) / 2 * scale), round(top + BLOSSOM_CENTER * height + 6 - (y0 + y1) / 2 * scale)
    ratio, bottom, shift = FIT[hat]
    scale = width * ratio / img.width
    sized = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    return sized, round(cx - sized.width / 2 + shift * width), round(top + bottom * height - sized.height)


def main(src: Path, folder: Path) -> None:
    hats = load_hats(src)
    for person in HEAD:
        sheet = Image.new("RGBA", (2048, 1024), (0, 0, 0, 0))
        for i, hat in enumerate(HATS):
            img, x, y = place(person, hat, hats[hat])
            # 칸 밖으로 나가는 부분은 잘라 낸다
            pad = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
            pad.alpha_composite(img, (x + 256, y + 256))
            sheet.alpha_composite(pad.crop((256, 256, 768, 768)), ((i % 4) * 512, (i // 4) * 512))
        sheet.save(folder / f"hats-{person}.png")
        print(f"저장: {folder / f'hats-{person}.png'}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_DIR)
