/**
 * 꾸미기 카탈로그: 캐릭터(모자 종류 + 옷 색)와 나이테 땅 테마.
 * 백엔드는 id 문자열만 저장한다. 그림은 프론트가 이 카탈로그로 그린다.
 */

export const CHARACTERS = [
  { id: "sprout", name: "새싹", desc: "잎사귀 모자를 쓴 새싹" },
  { id: "acorn", name: "도토리", desc: "단단한 도토리 모자" },
  { id: "mushroom", name: "버섯", desc: "점박이 버섯 모자" },
  { id: "cloud", name: "구름", desc: "몽글몽글 구름 모자" },
  { id: "blossom", name: "꽃잎", desc: "벚꽃 다섯 장 모자" },
  { id: "berry", name: "딸기", desc: "새콤한 딸기 모자" },
] as const;

export type CharacterId = (typeof CHARACTERS)[number]["id"];

/**
 * 사람(얼굴·머리 모양). 모자(CHARACTERS)와 따로 고른다.
 * 그림: people.webp(모자 없는 4명) + people-cloth.webp(옷 영역) + hats-<사람>.webp(그 사람 머리에 맞춘 모자 6종).
 * 고른 모자가 곧 안전모라서 공사장에서도 같은 모자를 쓴다. 그림은 apps/web/scripts/art/로 다시 만든다.
 */
export const PEOPLE = [
  { id: "girl1", name: "여자 1" },
  { id: "girl2", name: "여자 2" },
  { id: "boy1", name: "남자 1" },
  { id: "boy2", name: "남자 2" },
] as const;
export type PersonId = (typeof PEOPLE)[number]["id"];
export const DEFAULT_PERSON: PersonId = "girl1";
export const PEOPLE_ART_READY = true;
/** 모자 6종 그림이 있으면 켠다. 끄면 모자 없이 그린다 */
export const HATS_ART_READY = true;
/** 지금 그림으로 그릴 수 있는 사람인가 */
export const personAvailable = (id: string) => PEOPLE_ART_READY || id === DEFAULT_PERSON;

export const OUTFITS = [
  { id: "pink", name: "분홍", color: "#FF9EBB" },
  { id: "mint", name: "민트", color: "#8FDCC0" },
  { id: "lemon", name: "레몬", color: "#FFD66E" },
  { id: "lavender", name: "라벤더", color: "#BBA9FF" },
  { id: "sky", name: "하늘", color: "#8CCBF5" },
  { id: "peach", name: "복숭아", color: "#FFB48A" },
] as const;

export type OutfitId = (typeof OUTFITS)[number]["id"];

export type TreeKind = "round" | "pine" | "cherry" | "palm" | "snowpine" | "maple";

/** 배경에 떠다니는 것: 숲 잎사귀, 벚꽃 잎, 눈송이, 단풍잎 */
export type LandParticle = "leaf" | "petal" | "snow" | "maple";

export interface LandTheme {
  id: string;
  name: string;
  desc: string;
  /** 마을 뒤 하늘 (위 → 아래). 나이테 섬 그림은 모든 땅이 같고, 배경으로 계절을 나타낸다 */
  sky: [string, string];
  particle: LandParticle;
  ground: string;
  groundHi: string;
  groundStroke: string;
  ring: [string, string];
  ringStroke: string;
  ringText: string;
  bark: string;
  barkLine: string;
  path: string;
  trees: TreeKind[];
}

export const LANDS = [
  {
    id: "forest", name: "숲속 그루터기", desc: "초록 잔디와 둥근 나무",
    sky: ["#BCDDF4", "#EAF5E1"], particle: "leaf", ground: "#C8F1DE", groundHi: "#DDF8EA", groundStroke: "#7FD1AE",
    ring: ["#F6DDB4", "#EFCF9C"], ringStroke: "#C99560", ringText: "#8C5D30", bark: "#A8743F", barkLine: "#8C5D30", path: "#F3EBDD",
    trees: ["round", "pine", "round", "pine"],
  },
  {
    id: "blossom", name: "벚꽃 언덕", desc: "분홍 꽃나무가 피는 봄",
    sky: ["#F1BED6", "#FFEEF4"], particle: "petal", ground: "#D9F2D2", groundHi: "#EAF9E4", groundStroke: "#9ED39A",
    ring: ["#FBE6CF", "#F4D7B4"], ringStroke: "#D5A57A", ringText: "#94613A", bark: "#B37C55", barkLine: "#93603C", path: "#FFF0F4",
    trees: ["cherry", "cherry", "round", "cherry"],
  },
  {
    id: "snow", name: "눈꽃 숲", desc: "하얀 눈이 쌓인 겨울",
    sky: ["#C6D1F5", "#F3F6FF"], particle: "snow", ground: "#EEF5FF", groundHi: "#FFFFFF", groundStroke: "#B9CDEB",
    ring: ["#EDDCC7", "#E2CBAF"], ringStroke: "#B89371", ringText: "#7D5A3A", bark: "#9A7254", barkLine: "#7D5A3A", path: "#DDE7F7",
    trees: ["snowpine", "snowpine", "snowpine", "pine"],
  },
  {
    id: "autumn", name: "단풍 마을", desc: "주황 단풍이 물든 가을",
    sky: ["#F5C594", "#FFF1DF"], particle: "maple", ground: "#F1E6B9", groundHi: "#F8F0D2", groundStroke: "#D7C27C",
    ring: ["#F3D7AE", "#EAC48F"], ringStroke: "#C08750", ringText: "#83532A", bark: "#9E6A3A", barkLine: "#7F5128", path: "#FBF3E2",
    trees: ["maple", "round", "maple", "maple"],
  },
] as const satisfies readonly LandTheme[];

export type LandId = (typeof LANDS)[number]["id"];

export const landOf = (id: string | null | undefined): LandTheme => LANDS.find((l) => l.id === id) ?? LANDS[0];
export const outfitColor = (id: string | null | undefined) => OUTFITS.find((o) => o.id === id)?.color ?? OUTFITS[0].color;

/** 나이테 섬 그림은 어느 땅이든 '숲속 그루터기' 색 그대로. 계절은 하늘과 떠다니는 것(LandBackdrop)으로 바뀐다 */
export const ISLAND_FILTER = "saturate(1.08)";

/** 하늘 배경 (위 → 아래 그라데이션) */
export const landSky = (t: LandTheme) => `linear-gradient(to bottom, ${t.sky[0]}, ${t.sky[1]})`;
