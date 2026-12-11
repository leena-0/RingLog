import { readFile } from "node:fs/promises";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import sharp from "sharp";
import { VillageScene } from "@/components/village/VillageScene";
import { ART } from "@/components/village/ArtSprite";
import { landOf } from "@/lib/customize";
import type { Village } from "@/lib/api/types";

/** API GET /api/slack/village-snapshot 응답 (camelCase로 바꾼 뒤) */
export interface VillageSnapshot {
  village: Village;
  profile: { userId: number; personId: string | null; characterId: string | null; outfitId: string | null; landId: string | null; villageName: string };
}

/**
 * Slack 홈 탭 그림 비율(가로 : 세로). Slack은 이미지 블록 높이를 약 400px로 묶어서,
 * 정사각형에 가까우면 홈 탭 폭의 절반만 채운다. 데스크톱 홈 탭 폭에 맞춘 가로형.
 */
const ASPECT = 2.5;
/** 마을 그림(섬·건물) 높이(px). 최종 그림은 이 높이 + 위아래 여백, 폭은 ASPECT배 */
const CONTENT_HEIGHT = 640;

/**
 * 웹 마을 그림(VillageScene)을 그대로 서버에서 그려 JPEG로 만든다.
 * SVG 속 이미지 경로(/art/...)는 public 폴더의 그림을 PNG data URI로 바꿔 넣는다.
 * (librsvg는 외부 파일·WebP를 읽지 않는다)
 * 섬 위 빈 하늘은 잘라 내고, 양옆을 하늘로 넓혀 가로형으로 만든다.
 */
export async function renderVillageImage({ village, profile }: VillageSnapshot): Promise<Buffer> {
  const markup = renderToStaticMarkup(
    <VillageScene
      village={village}
      theme={landOf(profile.landId)}
      me={{ userId: profile.userId, personId: profile.personId, characterId: profile.characterId, outfitId: profile.outfitId }}
      villageName={profile.villageName}
      onOpenGuestbook={() => {}}
      preview
    />,
  );
  const scene = /<svg[\s\S]*<\/svg>/.exec(markup)?.[0];
  if (!scene) throw new Error("마을 그림을 그리지 못했어요");
  // 구름은 장면 맨 위 구석에 있어서, 남겨 두면 빈 하늘을 잘라 낼 수 없다. 배경에 따로 그린다
  // 우체통·방명록·정원 이름표도 Slack 그림에서는 작아서 읽히지 않으니 뺀다
  const svg = scene
    .replace(/<g[^>]*class="painted-clouds"[^>]*>[\s\S]*?<\/g>/, "")
    .replace(/<text[^>]*>(?:정원|우체통|방명록)<\/text>/g, "");
  const viewBox = /viewBox="([^"]+)"/.exec(svg)![1].split(" ").map(Number);
  const [vx, y, width, height] = viewBox; // 장면 가운데는 x=600
  const sky = landOf(profile.landId).sky;

  // 1) 하늘 없이(투명) 마을만 그리고, 그림이 있는 부분만 남긴다
  const inlined = await inlineArt(svg);
  // 장면 <svg>는 이 바깥 그림 안에 x=0부터 놓인다. 장면 좌표(가운데 600)를 바깥 좌표로 옮기려면 viewBox 시작점만큼 뺀다
  // (전에는 600에 그려서 이름 현판이 섬 가운데보다 왼쪽에 있었다)
  const doc = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="${viewBox.join(" ")}" width="${width}" height="${height}">
<defs>${inlined.defs}</defs>
${inlined.svg}
${nameplate(profile.villageName, 600 - vx, (nameplateY(svg) ?? y + height - 46) - y)}
</svg>`;
  const content = await sharp(Buffer.from(doc)).png().trim().resize({ height: CONTENT_HEIGHT }).toBuffer({ resolveWithObject: true });

  // 2) 가로형 배경 가운데에 얹는다. 배경은 웹 마을과 같은 땅별 풍경 그림(아래 풍경이 보이게 자른다)
  const pad = Math.round(CONTENT_HEIGHT * 0.06);
  const canvasH = content.info.height + pad * 2;
  const canvasW = Math.max(content.info.width + pad * 2, Math.round(canvasH * ASPECT));
  return sharp(await backdrop(profile.landId, canvasW, canvasH, sky))
    .composite([{ input: content.data, left: Math.round((canvasW - content.info.width) / 2), top: pad }])
    .jpeg({ quality: 85 })
    .toBuffer();
}

/** 웹 마을 배경(bg-sky-<땅>.webp)을 가로형으로 자른 것. 그림이 없으면 같은 땅의 하늘색과 구름 */
const SKY_ART = ["forest", "blossom", "snow", "autumn"];
const backdropCache = new Map<string, Promise<Buffer>>();
async function backdrop(landId: string | null, w: number, h: number, sky: readonly string[]): Promise<Buffer> {
  // 같은 땅·크기의 배경은 한 번만 자른다 (큰 풍경 그림을 매번 줄이면 그림마다 1초 가까이 더 걸린다)
  const key = `${landOf(landId).id}:${w}x${h}`;
  let cached = backdropCache.get(key);
  if (!cached) {
    cached = makeBackdrop(landId, w, h, sky);
    backdropCache.set(key, cached);
    cached.catch(() => backdropCache.delete(key));
  }
  return cached;
}

async function makeBackdrop(landId: string | null, w: number, h: number, sky: readonly string[]): Promise<Buffer> {
  const land = landOf(landId).id;
  try {
    const file = path.join(process.cwd(), "public", ART, `bg-sky-${SKY_ART.includes(land) ? land : "forest"}.webp`);
    return await sharp(await readFile(file)).resize(w, h, { fit: "cover", position: "bottom" }).png().toBuffer();
  } catch {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">
<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sky[0]}"/><stop offset="1" stop-color="${sky[1]}"/></linearGradient></defs>
<rect width="${w}" height="${h}" fill="url(#sky)"/>
${cloud(w * 0.12, h * 0.16, 1)}${cloud(w * 0.86, h * 0.22, 0.85)}${cloud(w * 0.93, h * 0.62, 0.6)}${cloud(w * 0.06, h * 0.7, 0.55)}
</svg>`;
    return sharp(Buffer.from(svg)).png().toBuffer();
  }
}

/** 웹 마을과 같은 모양의 구름 */
function cloud(cx: number, cy: number, scale: number) {
  return `<g transform="translate(${cx} ${cy}) scale(${scale})" fill="#fff" opacity="0.65"><ellipse cx="0" cy="12" rx="70" ry="17"/><ellipse cx="-30" cy="2" rx="27" ry="22"/><ellipse cx="12" cy="-4" rx="35" ry="29"/></g>`;
}

/** 웹과 같은 자리: 섬 그림(island-rings) 위에서 82% 높이 (PaintedVillageScene의 village-nameplate-anchor) */
function nameplateY(svg: string): number | null {
  const m = /island-rings\.webp" x="[-\d.]+" y="([-\d.]+)" width="[\d.]+" height="([\d.]+)"/.exec(svg);
  return m ? Number(m[1]) + Number(m[2]) * 0.82 : null;
}

/**
 * 웹 마을의 이름 현판(.village-nameplate, globals.css)과 같은 모양·크기의 금색 현판을 SVG로.
 * 웹 마을 그림(폭 1320)에서 현판은 글씨 9px·높이 23px·폭 최소 115px이라, 같은 장면 단위로 그린다.
 * 노란 그라데이션 판 + 진한 금색 테두리·바깥 테 + 양끝 나사 + 갈색 글씨.
 */
function nameplate(name: string, cx: number, cy: number) {
  const font = 9;
  const textW = [...name].reduce((sum, ch) => sum + (/[\u3131-\uD79D]/.test(ch) ? font : font * 0.6), 0);
  const w = Math.max(115, textW + 26 + 14);
  const h = 23;
  const x = -w / 2, y = -h / 2;
  const screw = (sx: number) => `<circle cx="${sx}" cy="0" r="3.5" fill="#f4bd0f" stroke="#daa006" stroke-width="1"/>`;
  return `<g transform="translate(${cx} ${cy})">
<defs><linearGradient id="plate" x1="0" y1="0" x2="0.35" y2="1"><stop offset="0" stop-color="#ffe047"/><stop offset="0.54" stop-color="#ffc516"/><stop offset="1" stop-color="#e9a607"/></linearGradient></defs>
<rect x="${x - 3}" y="${y - 3}" width="${w + 6}" height="${h + 8}" rx="${h / 2 + 3}" fill="#a46a13"/>
<rect x="${x - 3}" y="${y - 3}" width="${w + 6}" height="${h + 6}" rx="${h / 2 + 3}" fill="#b77b22"/>
<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${h / 2}" fill="url(#plate)" stroke="#d9910a" stroke-width="1.5"/>
<rect x="${x + 2}" y="${y + 2}" width="${w - 4}" height="${h - 4}" rx="${h / 2 - 2}" fill="none" stroke="#f7d340" stroke-width="1"/>
${screw(x + 3 + 3.5)}${screw(-x - 3 - 3.5)}
<text y="${font * 0.36}" text-anchor="middle" font-size="${font}" font-weight="600" fill="#725748" font-family="Noto Sans CJK KR, Apple SD Gothic Neo, NanumGothic, sans-serif">${escapeXml(name)}</text></g>`;
}

function escapeXml(s: string) {
  return s.replace(/[<>&"']/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&apos;" })[c]!);
}

const pngCache = new Map<string, Promise<string>>();
/** public 폴더의 그림 → PNG data URI. 한 번 만든 것은 서버가 떠 있는 동안 다시 쓴다 */
function dataUri(href: string): Promise<string> {
  let hit = pngCache.get(href);
  if (!hit) {
    const file = path.join(process.cwd(), "public", path.normalize(href).replace(/^(\.\.[/\\])+/, ""));
    hit = readFile(file).then((b) => sharp(b).png().toBuffer()).then((b) => `data:image/png;base64,${b.toString("base64")}`);
    hit.catch(() => pngCache.delete(href));
    pngCache.set(href, hit);
  }
  return hit;
}

/**
 * 같은 그림 시트를 수십 번 쓰므로 data URI는 defs에 한 번만 넣고 <use>로 가리킨다.
 * 시트 이미지는 늘 `<image href=".." width=".." height=".."/>` 모양(ArtSprite)이다.
 */
async function inlineArt(svg: string): Promise<{ svg: string; defs: string }> {
  const hrefs = [...new Set([...svg.matchAll(/href="([^"]+)"/g)].map((m) => m[1]).filter((h) => h.startsWith(`${ART}/`)))];
  const ids = new Map(hrefs.map((h, i) => [h, `art-${i}`]));
  const uris = new Map(await Promise.all(hrefs.map(async (h) => [h, await dataUri(h)] as const)));
  const sheets = new Map<string, string>();
  let out = svg.replace(/<image href="([^"]+)" width="([\d.]+)" height="([\d.]+)"\/>/g, (all, href: string, w: string, h: string) => {
    const id = ids.get(href);
    if (!id) return all;
    const key = `${id}-${w}x${h}`;
    sheets.set(key, `<image id="${key}" href="${uris.get(href)}" width="${w}" height="${h}"/>`);
    return `<use href="#${key}"/>`;
  });
  // 섬·화단처럼 한 번만 쓰는 그림은 그 자리에 바로 넣는다
  out = out.replace(/href="([^"]+)"/g, (all, href: string) => (uris.has(href) ? `href="${uris.get(href)}"` : all));
  return { svg: out, defs: [...sheets.values()].join("") };
}
