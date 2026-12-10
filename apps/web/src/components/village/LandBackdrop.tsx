import type { CSSProperties } from "react";
import type { LandTheme } from "@/lib/customize";

/** 자리·속도를 매번 같게 (서버·브라우저 그림이 어긋나지 않도록 난수 대신 고정 값) */
const SEEDS = [
  [4, 0, 13, 18], [12, 6, 17, -22], [21, 3, 15, 12], [29, 9, 19, -15], [38, 1, 14, 20],
  [46, 7, 18, -10], [55, 4, 16, 16], [63, 10, 20, -18], [71, 2, 15, 14], [80, 8, 17, -12],
  [88, 5, 19, 22], [95, 11, 16, -16], [17, 12, 21, 10], [59, 13, 18, -20],
] as const;
/** dense일 때 더 떨어지는 잎 6장 (위 자리 사이사이) */
const EXTRA_SEEDS = [
  [8, 14, 16, 15], [33, 5, 20, 18], [50, 11, 19, 12], [67, 15, 17, -14], [84, 13, 15, -18], [25, 16, 18, -12],
] as const;

/**
 * 나이테 땅(계절) 배경. 하늘색 위로 잎사귀·벚꽃 잎·눈송이·단풍잎이 천천히 떨어진다.
 * 부모는 position과 isolation(또는 z-index)을 가져야 하고, 이 층은 그 뒤에 깔린다.
 * still이면 움직이지 않는 작은 미리보기(땅 고르기 카드)용. 움직임 줄이기 설정이면 멈춘다.
 */
export function LandBackdrop({ land, still = false, count, dense = false }: { land: LandTheme; still?: boolean; count?: number; /** 로그인 화면처럼 더 많이 떨어지게 (14장 → 20장) */ dense?: boolean }) {
  const seeds = dense ? [...SEEDS, ...EXTRA_SEEDS] : SEEDS;
  return (
    <div className={`land-backdrop${still ? " is-still" : ""}`} aria-hidden="true">
      {seeds.slice(0, count ?? seeds.length).map(([x, delay, duration, drift], i) => (
        <span
          key={i}
          className="land-particle"
          style={{ left: `${x}%`, top: still ? `${(i * 37) % 90}%` : undefined, "--delay": `-${delay}s`, "--dur": `${duration}s` } as CSSProperties}
        >
          <i className={`land-shape land-${land.particle}`} style={{ "--drift": `${drift}px`, "--size": `${0.7 + (i % 4) * 0.15}` } as CSSProperties} />
        </span>
      ))}
    </div>
  );
}
