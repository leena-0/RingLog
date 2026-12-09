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
  const svg = scene.replace(/<g[^>]*class="painted-clouds"[^>]*>[\s\S]*?<\/g>/, "");
  const viewBox = /viewBox="([^"]+)"/.exec(svg)![1].split(" ").map(Number);
  const [, y, width, height] = viewBox; // 장면 가운데는 x=600
  const sky = landOf(profile.landId).sky;

  // 1) 하늘 없이(투명) 마을만 그리고, 그림이 있는 부분만 남긴다
  const inlined = await inlineArt(svg);
  const doc = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="${viewBox.join(" ")}" width="${width}" height="${height}">
<defs>${inlined.defs}</defs>
${inlined.svg}
${nameplate(profile.villageName, 600, y + height - 46)}
</svg>`;
  const content = await sharp(Buffer.from(doc)).png().trim().resize({ height: CONTENT_HEIGHT }).toBuffer({ resolveWithObject: true });

  // 2) 가로형 하늘 배경 가운데에 얹는다
  const pad = Math.round(CONTENT_HEIGHT * 0.06);
  const canvasH = content.info.height + pad * 2;
  const canvasW = Math.max(content.info.width + pad * 2, Math.round(canvasH * ASPECT));
  const backdrop = `<svg xmlns="http://www.w3.org/2000/svg" width="${canvasW}" height="${canvasH}">
<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sky[0]}"/><stop offset="1" stop-color="${sky[1]}"/></linearGradient></defs>
<rect width="${canvasW}" height="${canvasH}" fill="url(#sky)"/>
${cloud(canvasW * 0.12, canvasH * 0.16, 1)}${cloud(canvasW * 0.86, canvasH * 0.22, 0.85)}${cloud(canvasW * 0.93, canvasH * 0.62, 0.6)}${cloud(canvasW * 0.06, canvasH * 0.7, 0.55)}
</svg>`;
  return sharp(Buffer.from(backdrop))
    .composite([{ input: content.data, left: Math.round((canvasW - content.info.width) / 2), top: pad }])
    .jpeg({ quality: 85 })
    .toBuffer();
}

/** 웹 마을과 같은 모양의 구름 */
function cloud(cx: number, cy: number, scale: number) {
  return `<g transform="translate(${cx} ${cy}) scale(${scale})" fill="#fff" opacity="0.65"><ellipse cx="0" cy="12" rx="70" ry="17"/><ellipse cx="-30" cy="2" rx="27" ry="22"/><ellipse cx="12" cy="-4" rx="35" ry="29"/></g>`;
}

/** 웹에서는 HTML로 그리는 마을 이름 현판을 SVG로 간단히 */
function nameplate(name: string, cx: number, cy: number) {
  const w = Math.max(160, [...name].length * 24 + 48);
  return `<g transform="translate(${cx} ${cy})"><rect x="${-w / 2}" y="-22" width="${w}" height="44" rx="12" fill="#f4e2b4" stroke="#b58f4f" stroke-width="3"/>
<text y="8" text-anchor="middle" font-size="22" font-weight="700" fill="#5b4527" font-family="Noto Sans CJK KR, Apple SD Gothic Neo, NanumGothic, sans-serif">${escapeXml(name)}</text></g>`;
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
