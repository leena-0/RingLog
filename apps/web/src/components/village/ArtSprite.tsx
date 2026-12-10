import { useId, type CSSProperties } from "react";
import { DEFAULT_PERSON, HATS_ART_READY, PEOPLE, PEOPLE_ART_READY, outfitColor, type PersonId } from "@/lib/customize";

export const ART = "/art/ringlog-v1";
type Rect = readonly [number, number, number, number];

type Sheet = "sprites" | "floors" | "characters-front" | "people" | "people-cloth" | `hats-${PersonId}`;
const SHEETS: Record<Sheet, { size: [number, number]; columns: number; ext: string }> = {
  sprites: { size: [1254, 1254], columns: 4, ext: "webp" },
  floors: { size: [2172, 724], columns: 3, ext: "webp" },
  "characters-front": { size: [1536, 1024], columns: 3, ext: "webp" },
  // 모자 없는 사람 4명 (PEOPLE 순서), 칸 512
  people: { size: [2048, 512], columns: 4, ext: "webp" },
  // people 그림과 같은 자리의 옷 영역(흰색). 옷 색은 여기에만 입힌다
  "people-cloth": { size: [2048, 512], columns: 4, ext: "webp" },
  // 사람마다 머리에 맞춰 둔 모자 6종(HATS 순서). 사람 칸에 그대로 겹친다. scripts/art/hats.py로 만든 PNG를 webp로 바꿔 쓴다 (크기가 4분의 1)
  "hats-girl1": { size: [2048, 1024], columns: 4, ext: "webp" },
  "hats-girl2": { size: [2048, 1024], columns: 4, ext: "webp" },
  "hats-boy1": { size: [2048, 1024], columns: 4, ext: "webp" },
  "hats-boy2": { size: [2048, 1024], columns: 4, ext: "webp" },
};

/** Draw a source rectangle without modifying the generated raster artwork. */
export function ArtSprite({ sheet = "sprites", cell = 0, rect, x, y, width, height = width, style, className }: {
  sheet?: Sheet; cell?: number; rect?: Rect;
  x: number; y: number; width: number; height?: number; style?: CSSProperties; className?: string;
}) {
  const { size, columns, ext } = SHEETS[sheet];
  const unit = size[0] / columns;
  const box = rect ?? [(cell % columns) * unit, Math.floor(cell / columns) * unit, unit, unit];
  return <svg x={x} y={y} width={width} height={height} viewBox={box.join(" ")} preserveAspectRatio="none" overflow="hidden" aria-hidden="true" style={style} className={className}>
    <image href={`${ART}/${sheet}.${ext}`} width={size[0]} height={size[1]} />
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
/**
 * 사람 + 모자를 고른다. 고른 모자가 곧 안전모라서 공사 중인 인부도 같은 모습으로 일한다.
 * 사람 그림이 없으면 예전 그림(여자1·모자 일체형, 인부 1종)을 쓴다.
 */
function bodySprite(person: string | null | undefined, kind: string | null | undefined, worker: boolean) {
  const hat = Math.max(0, HATS.indexOf(kind ?? "sprout"));
  if (PEOPLE_ART_READY) {
    const p = Math.max(0, PEOPLE.findIndex((x) => x.id === person));
    const id = PEOPLE[p]?.id ?? DEFAULT_PERSON;
    return { sheet: "people" as const, cell: p, hat: HATS_ART_READY ? hat : null, hatSheet: `hats-${id}` as const };
  }
  return { sheet: worker ? "sprites" as const : "characters-front" as const, cell: worker ? 13 : hat, hat: null, hatSheet: null };
}

export function PaintedCharacter({ person, kind, outfitId, worker = false, bare = false, x, y, size = 65, active = false }: { person?: string | null; kind?: string | null; outfitId?: string | null; worker?: boolean; /** 모자 없이 사람만 */ bare?: boolean; x: number; y: number; size?: number; active?: boolean }) {
  const maskId = useId();
  const { sheet, cell, hat, hatSheet } = bodySprite(person, kind, worker);
  const box = { x: -size / 2, y: -size, width: size };
  return <g transform={`translate(${x} ${y})`}><g className={active ? "painted-worker" : undefined}>
    <ArtSprite sheet={sheet} cell={cell} {...box} />
    {outfitId && (sheet === "people"
      ? <>
        {/* 옷 영역 그림을 마스크로 써서 피부·머리·가방은 그대로 두고 옷에만 색을 입힌다 */}
        <defs><mask id={maskId} maskUnits="userSpaceOnUse" {...box} height={size}><ArtSprite sheet="people-cloth" cell={cell} {...box} /></mask></defs>
        <rect {...box} height={size} fill={outfitColor(outfitId)} opacity={.72} mask={`url(#${maskId})`} style={{ mixBlendMode: "multiply" }} />
      </>
      : <>
        <defs><mask id={maskId} maskUnits="userSpaceOnUse" {...box} height={size}><ArtSprite sheet={sheet} cell={cell} {...box} style={{ filter: "brightness(0) invert(1)" }} /></mask></defs>
        <g fill={outfitColor(outfitId)} opacity={.72} mask={`url(#${maskId})`} style={{ mixBlendMode: "multiply" }}>
          {/* Broad fabric panels follow the shared silhouette of all six painted characters. */}
          <path d={`M${-size*.13} ${-size*.59} Q${-size*.22} ${-size*.58} ${-size*.235} ${-size*.48} Q${-size*.22} ${-size*.4} ${-size*.115} ${-size*.39} L${size*.135} ${-size*.39} Q${size*.22} ${-size*.41} ${size*.225} ${-size*.49} Q${size*.2} ${-size*.58} ${size*.11} ${-size*.59} Q0 ${-size*.52} ${-size*.13} ${-size*.59}Z`} />
          <path d={`M${-size*.115} ${-size*.4} Q${-size*.23} ${-size*.3} ${-size*.175} ${-size*.2} Q${-size*.1} ${-size*.165} ${-size*.02} ${-size*.21} L0 ${-size*.34} L${size*.035} ${-size*.21} Q${size*.135} ${-size*.17} ${size*.2} ${-size*.22} Q${size*.235} ${-size*.32} ${size*.13} ${-size*.4}Z`} />
        </g>
      </>)}
    {hat !== null && hatSheet && !bare && <ArtSprite sheet={hatSheet} cell={hat} {...box} />}
  </g></g>;
}

/** 마을의 내 캐릭터 얼굴(모자 포함)만 동그랗게. 계정 버튼처럼 작은 자리에 쓴다 */
export function PaintedFace({ person, kind, outfitId, size = 28 }: { person?: string | null; kind?: string | null; outfitId?: string | null; size?: number }) {
  // 전신(512 칸) 중 머리(모자 포함)가 있는 위쪽을 크게 보여 준다
  const view = !PEOPLE_ART_READY ? "145 15 240 240" : HATS_ART_READY ? "150 30 212 212" : "160 60 192 192";
  return <svg width={size} height={size} viewBox={view} aria-hidden="true" className="shrink-0 rounded-full" style={{ background: `color-mix(in srgb, ${outfitColor(outfitId)} 40%, #fffdf8)` }}>
    <g transform="translate(256 512) scale(5.12)"><PaintedCharacter person={person} kind={kind} outfitId={outfitId} x={0} y={0} size={100} /></g>
  </svg>;
}

/** 마을과 같은 그림 캐릭터 전신 (옷 색 포함). HTML 안에서 쓴다 */
export function PaintedBadge({ person, kind, outfitId, bare, size = 64 }: { person?: string | null; kind?: string | null; outfitId?: string | null; bare?: boolean; size?: number }) {
  // 모자 없는 그림(bare)은 머리 위가 비어 아래로 처져 보여서, 위아래 여백이 같도록 조금 올린다
  return <svg width={size} height={size} viewBox={bare ? "-50 -94 100 100" : "-50 -100 100 100"} aria-hidden="true" className="shrink-0">
    <PaintedCharacter person={person} kind={kind} outfitId={outfitId} bare={bare} x={0} y={0} size={100} />
  </svg>;
}
