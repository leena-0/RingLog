"""모자 없는 사람 4명 원본(투명 배경, 가로로 나란히)을 people.png(2048x512, 칸 512)로 만든다.

사용: python3 -I people.py <원본.png> [출력 폴더]
- 원본에서 사람을 왼쪽부터 여자1, 여자2, 남자1, 남자2 순서로 찾는다.
- 네 명을 같은 비율로 줄여 칸 가운데, 발끝 y=498에 맞춘다. 머리 위는 모자 자리로 비워 둔다.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "public/art/ringlog-v1"
TALLEST = 428  # 가장 큰 사람의 높이(px). 모자가 칸 안에 들어가도록 남긴 값
FEET_Y = 498


def columns(alpha: np.ndarray) -> list[tuple[int, int]]:
    """불투명 픽셀이 있는 가로 구간. 손끝이 닿아 붙은 두 사람도 빈 열 하나로 나뉜다."""
    occupied = (alpha > 128).any(axis=0)
    runs, start = [], None
    for x, on in enumerate(occupied):
        if on and start is None:
            start = x
        if not on and start is not None:
            runs.append((start, x))
            start = None
    if start is not None:
        runs.append((start, len(occupied)))
    return [r for r in runs if r[1] - r[0] > 40]


def main(src: Path, out: Path) -> None:
    image = Image.open(src).convert("RGBA")
    runs = columns(np.array(image)[..., 3])
    if len(runs) != 4:
        sys.exit(f"사람 4명을 찾지 못했어요 (찾은 구간 {len(runs)}개): {runs}")
    parts, heights = [], []
    for x0, x1 in runs:
        part = image.crop((x0, 0, x1, image.height))
        alpha = np.array(part)[..., 3]
        ys, xs = np.where((alpha > 20).any(1))[0], np.where((alpha > 20).any(0))[0]
        parts.append(part.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)))
        body = np.where((alpha > 40).any(1))[0]  # 흐린 가장자리를 빼고 잰 키
        heights.append(body.max() - body.min())
    scale = TALLEST / max(heights)
    sheet = Image.new("RGBA", (2048, 512), (0, 0, 0, 0))
    for i, part in enumerate(parts):
        w, h = round(part.width * scale), round(part.height * scale)
        sheet.alpha_composite(part.resize((w, h), Image.LANCZOS), (i * 512 + 256 - w // 2, FEET_Y - h))
    out.mkdir(parents=True, exist_ok=True)
    sheet.save(out / "people.png")
    print(f"저장: {out / 'people.png'}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT)
