import { ART } from "@/components/village/ArtSprite";
import { LandBackdrop } from "@/components/village/LandBackdrop";
import { landSky, type LandTheme } from "@/lib/customize";

/**
 * 땅(계절)마다 배경 그림 (public/art/ringlog-v1/bg-sky-<땅>.webp, 1920x1080)
 * 위는 맑은 하늘, 아래는 땅마다 다른 산·숲 풍경과 구름 바다. 눈꽃은 숲 그림을 겨울빛으로 바꾼 것이다.
 */
const LANDS = ["forest", "blossom", "snow", "autumn"];

/** 화면 양옆 하늘에 뜬 수채화 구름 (마을 장면 위쪽 구름과 같은 그림, 크기는 제각각) */
const SIDE_CLOUDS = [
  { src: "bg-cloud-3", left: "2%", top: "14%", width: "15vw", opacity: 0.9 },
  { src: "bg-cloud-1", left: "-1%", top: "36%", width: "9vw", opacity: 0.8 },
  { src: "bg-cloud-1", left: "9%", top: "52%", width: "6vw", opacity: 0.7, flip: true },
  { src: "bg-cloud-3", right: "1%", top: "30%", width: "12vw", opacity: 0.85, flip: true },
  { src: "bg-cloud-1", right: "10%", top: "47%", width: "7vw", opacity: 0.75 },
  { src: "bg-cloud-3", right: "-2%", top: "58%", width: "10vw", opacity: 0.8 },
];

/**
 * 내 마을 화면 전체 배경. 고른 땅의 하늘 그림을 화면에 꽉 채우고, 그 위로 잎·벚꽃잎·눈·단풍잎이 떨어진다.
 * 그림을 받는 동안에는 같은 땅의 하늘색이 먼저 보인다.
 */
export function SkyBackdrop({ theme }: { theme: LandTheme }) {
  const land = LANDS.includes(theme.id) ? theme.id : "forest";
  return (
    <div
      className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-cover bg-center transition-[background-image] duration-700"
      style={{ backgroundImage: `url(${ART}/bg-sky-${land}.webp), ${landSky(theme)}` }}
      aria-hidden="true"
    >
      {SIDE_CLOUDS.map(({ src, flip, opacity, ...pos }, i) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img key={i} src={`${ART}/${src}.webp`} alt="" className="absolute h-auto" style={{ ...pos, opacity, transform: flip ? "scaleX(-1)" : undefined }} />
      ))}
      <LandBackdrop land={theme} dense />
    </div>
  );
}
