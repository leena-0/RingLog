import { useId, type CSSProperties } from "react";
import { outfitColor } from "@/lib/customize";

export const ART = "/art/ringlog-v1";
type Rect = readonly [number, number, number, number];

/** Draw a source rectangle without modifying the generated raster artwork. */
export function ArtSprite({ sheet = "sprites", cell = 0, rect, x, y, width, height = width, style, className }: {
  sheet?: "sprites" | "floors" | "characters-front"; cell?: number; rect?: Rect;
  x: number; y: number; width: number; height?: number; style?: CSSProperties; className?: string;
}) {
  const size = sheet === "floors" ? [2172, 724] : sheet === "characters-front" ? [1536, 1024] : [1254, 1254];
  const columns = sheet === "characters-front" ? 3 : 4;
  const unit = size[0] / columns;
  const box = rect ?? [(cell % columns) * unit, Math.floor(cell / columns) * unit, unit, unit];
  return <svg x={x} y={y} width={width} height={height} viewBox={box.join(" ")} preserveAspectRatio="none" overflow="hidden" aria-hidden="true" style={style} className={className}>
    <image href={`${ART}/${sheet}.${sheet === "characters-front" ? "png" : "webp"}`} width={size[0]} height={size[1]} />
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
  const maskId = useId();
  const cell = worker ? 13 : Math.max(0, HATS.indexOf(kind ?? "sprout"));
  const sheet = worker ? "sprites" : "characters-front";
  return <g transform={`translate(${x} ${y})`}><g className={active ? "painted-worker" : undefined}>
    <defs><mask id={maskId} maskUnits="userSpaceOnUse" x={-size / 2} y={-size} width={size} height={size}><ArtSprite sheet={sheet} cell={cell} x={-size / 2} y={-size} width={size} style={{ filter: "brightness(0) invert(1)" }} /></mask></defs>
    <ArtSprite sheet={sheet} cell={cell} x={-size / 2} y={-size} width={size} />
    {outfitId && <g fill={outfitColor(outfitId)} opacity={.72} mask={`url(#${maskId})`} style={{ mixBlendMode: "multiply" }}>
      {/* Broad fabric panels follow the shared silhouette of all six painted characters. */}
      <path d={`M${-size*.13} ${-size*.59} Q${-size*.22} ${-size*.58} ${-size*.235} ${-size*.48} Q${-size*.22} ${-size*.4} ${-size*.115} ${-size*.39} L${size*.135} ${-size*.39} Q${size*.22} ${-size*.41} ${size*.225} ${-size*.49} Q${size*.2} ${-size*.58} ${size*.11} ${-size*.59} Q0 ${-size*.52} ${-size*.13} ${-size*.59}Z`} />
      <path d={`M${-size*.115} ${-size*.4} Q${-size*.23} ${-size*.3} ${-size*.175} ${-size*.2} Q${-size*.1} ${-size*.165} ${-size*.02} ${-size*.21} L0 ${-size*.34} L${size*.035} ${-size*.21} Q${size*.135} ${-size*.17} ${size*.2} ${-size*.22} Q${size*.235} ${-size*.32} ${size*.13} ${-size*.4}Z`} />
    </g>}
  </g></g>;
}
