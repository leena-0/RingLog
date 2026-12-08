import { liveApi, type RingtopiaApi } from "./client";
import { mockApi } from "../mock/api";

export const API_MODE = (process.env.NEXT_PUBLIC_API_MODE ?? "mock") as "mock" | "live";

/** 화면은 항상 이 객체만 쓴다. .env.local의 NEXT_PUBLIC_API_MODE로 바꾼다. */
export const api: RingtopiaApi = API_MODE === "live" ? liveApi : mockApi;

export * from "./types";
