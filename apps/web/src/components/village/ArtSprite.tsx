import type { CSSProperties } from "react";
import { outfitColor } from "@/lib/customize";

export const ART = "/art/ringlog-v1";
type Rect = readonly [number, number, number, number];

/** Draw a source rectangle without modifying the generated raster artwork. */
export function ArtSprite({ sheet = "sprites", cell = 0, rect, x, y, width, height = width, style, className }: {
  sheet?: "sprites" | "floors" | "characters"; cell?: number; rect?: Rect;
  x: number; y: number; width: number; height?: number; style?: CSSProperties; className?: string;
}) {
  const size = sheet === "floors" ? [2172, 724] : sheet === "characters" ? [1536, 1024] : [1254, 1254];
  const columns = sheet === "characters" ? 3 : 4;
  const unit = size[0] / columns;
  const box = rect ?? [(cell % columns) * unit, Math.floor(cell / columns) * unit, unit, unit];
  return <svg x={x} y={y} width={width} height={height} viewBox={box.join(" ")} preserveAspectRatio="none" overflow="hidden" aria-hidden="true" style={style} className={className}>
    <image href={`${ART}/${sheet}.webp`} width={size[0]} height={size[1]} />
  </svg>;
}

const CROPS: Rect[][] = [
  [[145, 5, 510, 340], [116, 350, 560, 194], [118, 545, 565, 179]],
  [[822, 5, 530, 340], [800, 350, 570, 194], [790, 545, 590, 179]],
  [[1510, 5, 520, 340], [1480, 350, 580, 194], [1480, 545, 580, 179]],
];
export function FloorArt({ variant, part, ...position }: { variant: number; part: number; x: number; y: number; width: number; height: number }) {
  return <ArtSprite sheet="floors" rect={CROPS[variant % 3][part]} {...position} />;
}

const HATS = ["sprout", "acorn", "mushroom", "cloud", "blossom", "berry"];
export function PaintedCharacter({ kind, outfitId, worker = false, x, y, size = 65, active = false }: { kind?: string | null; outfitId?: string | null; worker?: boolean; x: number; y: number; size?: number; active?: boolean }) {
  return <g transform={`translate(${x} ${y})`}><g className={active ? "painted-worker" : undefined}>
    <ArtSprite sheet={worker ? "sprites" : "characters"} cell={worker ? 13 : Math.max(0, HATS.indexOf(kind ?? "sprout"))} x={-size / 2} y={-size} width={size} />
    {outfitId && <path d={`M${-size * .08} ${-size * .4} q${size * .09} ${size * .035} ${size * .18} 0 l0 ${size * .035} q${-size * .09} ${size * .025} ${-size * .18} 0z`} fill={outfitColor(outfitId)} opacity={.85} />}
  </g></g>;
}
