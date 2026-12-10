import { ART } from "@/components/village/ArtSprite";
import { LandBackdrop } from "@/components/village/LandBackdrop";
import { landSky, type LandTheme } from "@/lib/customize";

/**
 * 배경 그림 (public/art/ringlog-v1/bg-*.webp)
 * - bg-land: 아래쪽 구름 바다(운해)와 그 사이로 보이는 먼 초록 산 두 겹 (1920x560). 위쪽은 하늘로 부드럽게 녹아든다
 * - bg-cloud-1, bg-cloud-3: 위는 햇빛에 하얗고 아래는 그늘진 뭉게구름
 */
const CLOUD_SIZE: Record<number, [number, number]> = { 1: [547, 149], 3: [498, 183] };
/** 높은 하늘 구름 [번호, x, y, 크기, 좌우 뒤집기, 불투명도] */
const CLOUDS = [[3, 60, 90, 0.55, 0, 0.9], [1, 1500, 140, 0.5, 1, 0.85]] as const;

/** 좌우 뒤집기: 그림 가운데를 축으로 거울처럼 */
const mirror = (cx: number) => `translate(${cx} 0) scale(-1 1) translate(${-cx} 0)`;

/**
 * 내 마을 화면 전체 배경. 마을 섬이 하늘에 떠 있고, 그 아래로 구름 바다와 먼 초록 산이 펼쳐진다.
 * 고른 나이테 땅(계절)에 맞춰 하늘색과 떨어지는 잎만 바뀌고, 산과 구름 바다는 모든 땅이 같다.
 */
export function SkyBackdrop({ theme }: { theme: LandTheme }) {
  return (
    <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden transition-[background] duration-700" style={{ background: landSky(theme) }} aria-hidden="true">
      <LandBackdrop land={theme} dense />
      <svg viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMax slice" className="absolute inset-0 h-full w-full">
        {CLOUDS.map(([n, x, y, s, flip, op], i) => {
          const [w, h] = CLOUD_SIZE[n];
          return (
            <g key={`${x}-${y}`} className="painted-clouds" style={{ animationDelay: `${-i * 2.3}s` }}>
              <image href={`${ART}/bg-cloud-${n}.webp`} x={x} y={y} width={w * s} height={h * s} opacity={op} transform={flip ? mirror(x + (w * s) / 2) : undefined} />
            </g>
          );
        })}
        <image href={`${ART}/bg-land.webp`} x={0} y={520} width={1920} height={560} preserveAspectRatio="none" />
      </svg>
    </div>
  );
}
