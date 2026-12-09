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

/** Slack 홈 탭에 넣는 마을 그림 폭(px). 장면 폭 1320보다 조금 작게 */
const OUTPUT_WIDTH = 1200;

/**
 * 웹 마을 그림(VillageScene)을 그대로 서버에서 그려 JPEG로 만든다.
 * SVG 속 이미지 경로(/art/...)는 public 폴더의 그림을 PNG data URI로 바꿔 넣는다.
 * (librsvg는 외부 파일·WebP를 읽지 않는다)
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
  const svg = /<svg[\s\S]*<\/svg>/.exec(markup)?.[0];
  if (!svg) throw new Error("마을 그림을 그리지 못했어요");
  const viewBox = /viewBox="([^"]+)"/.exec(svg)![1].split(" ").map(Number);
  const [x, y, width, height] = viewBox; // 장면 가운데는 x=600
  const sky = landOf(profile.landId).sky;

  const inlined = await inlineArt(svg);
  const doc = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="${viewBox.join(" ")}" width="${width}" height="${height}">
<defs><linearGradient id="slack-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sky[0]}"/><stop offset="1" stop-color="${sky[1]}"/></linearGradient>${inlined.defs}</defs>
<rect x="${x}" y="${y}" width="${width}" height="${height}" fill="url(#slack-sky)"/>
${inlined.svg}
${nameplate(profile.villageName, 600, y + height - 46)}
</svg>`;
  return sharp(Buffer.from(doc)).resize({ width: OUTPUT_WIDTH }).jpeg({ quality: 85 }).toBuffer();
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
