import type { NextApiRequest, NextApiResponse } from "next";
import { renderVillageImage, type VillageSnapshot } from "@/lib/village-image";

/**
 * Slack 앱 홈 탭에 넣는 내 마을 그림 (JPEG). GET /api/village-image?token=..&v=..
 *
 * 웹 마을 그림(클라이언트 컴포넌트)을 react-dom/server로 그려야 해서 App Router 대신
 * Pages Router API 라우트에 둔다. (App Router 라우트는 react-dom/server를 막는다)
 * /api/*는 원래 FastAPI로 가므로 Caddy가 이 경로만 웹으로 보낸다 (deploy/Caddyfile).
 * Slack이 로그인 없이 가져가므로 API가 서명한 token으로 누구 마을인지 정한다.
 * v는 마을이 바뀔 때마다 달라지는 값으로, Slack 캐시를 깨기 위한 것이라 여기서는 쓰지 않는다.
 */

/** 웹 서버가 API를 부르는 주소. 도커에서는 http://api:8000 (deploy/docker-compose.yml) */
const API = (process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

/** 그리는 데 1~3초 걸려서, 마을이 그대로면 그려 둔 그림을 다시 쓴다 (마을 데이터 → JPEG) */
const rendered = new Map<string, Buffer>();

function toCamel<T>(value: unknown): T {
  if (Array.isArray(value)) return value.map((v) => toCamel(v)) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([k, v]) => [k.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase()), toCamel(v)]),
    ) as T;
  }
  return value as T;
}

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  const token = typeof req.query.token === "string" ? req.query.token : "";
  if (req.method !== "GET" || !token) return res.status(400).send("token이 필요해요");
  const api = await fetch(`${API}/api/slack/village-snapshot?token=${encodeURIComponent(token)}`, { cache: "no-store" });
  if (!api.ok) return res.status(api.status === 404 ? 404 : 502).send("마을을 찾을 수 없어요");
  const snapshot = await api.text();
  let image = rendered.get(snapshot);
  if (!image) {
    image = await renderVillageImage(toCamel<VillageSnapshot>(JSON.parse(snapshot)));
    rendered.set(snapshot, image);
    if (rendered.size > 50) rendered.delete(rendered.keys().next().value!);
  }
  res.setHeader("Content-Type", "image/jpeg");
  res.setHeader("Cache-Control", "public, max-age=86400");
  res.send(image);
}
