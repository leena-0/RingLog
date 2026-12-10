import { useId } from "react";
import { ART } from "./ArtSprite";

/**
 * island-rings.webp(1536×1024)에는 나이테 3칸이 그려져 있다. 원본 좌표로 잰 타원 [cx, cy, rx, ry]:
 * 0은 잔디 가장자리, 1·2는 나이테 사이 홈, 3은 바깥 테두리.
 * 아래쪽 칸이 두껍고 위쪽 칸이 얇아서(비스듬히 본 그림) 가운데도 아래로 내려간다.
 */
const EDGES = [[752, 370, 560, 214], [754, 386, 602, 242], [758, 402, 644, 282], [754, 422, 676, 314]] as const;
/** 잔디 가장자리 그늘까지 함께 옮기려고 잔디 타원보다 조금 크게 자른다 */
const EDGE_PAD = 6;
/** 나이테 칸 가운데 높이 (원본 y ÷ 1024), 안쪽 칸부터 */
const BAND_Y = [606 / 1024, 656 / 1024, 710 / 1024];

export const MAX_RINGS = 3;

/** n개 나이테 중 i번째(오래된 것 0)의 칸 가운데 높이 비율. 바깥 칸부터 채우고 안쪽은 잔디가 덮는다 */
export const ringBandY = (i: number, n: number) => BAND_Y[MAX_RINGS - Math.min(n, MAX_RINGS) + i];

/**
 * 나이테 개수만큼만 보이게, 안 쓰는 안쪽 칸을 잔디로 덮는다.
 * 섬 그림의 잔디를 키워 (3 - n)번째 홈까지 덮으면 잔디 가장자리 그늘도 그 홈 자리에 그대로 온다.
 * 섬 그림과 같은 자리(x, y)와 크기(width, height)를 받는다.
 */
export function RingCover({ count, x, y, width, height, filter }: { count: number; x: number; y: number; width: number; height: number; filter?: string }) {
  const id = useId().replace(/:/g, "");
  const k = MAX_RINGS - Math.max(0, Math.min(MAX_RINGS, count));
  if (k === 0) return null;
  const [cx0, cy0, rx0, ry0] = EDGES[0];
  const [cx, cy, rx, ry] = EDGES[k];
  const sx = rx / rx0, sy = ry / ry0;
  return (
    <g transform={`translate(${x} ${y}) scale(${width / 1536} ${height / 1024})`} aria-hidden="true">
      <clipPath id={`${id}-grass`}><ellipse cx={cx} cy={cy} rx={(rx0 + EDGE_PAD) * sx} ry={(ry0 + EDGE_PAD) * sy} /></clipPath>
      <g clipPath={`url(#${id}-grass)`}>
        <image href={`${ART}/island-rings.webp`} width={1536} height={1024} preserveAspectRatio="none" style={{ filter }}
          transform={`translate(${cx - cx0 * sx} ${cy - cy0 * sy}) scale(${sx} ${sy})`} />
      </g>
    </g>
  );
}
