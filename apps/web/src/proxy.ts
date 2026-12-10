import { NextResponse, type NextRequest } from "next/server";

/** 백엔드 로그인 세션 쿠키 이름 (apps/api app/core/config.py의 session_cookie와 같게) */
const SESSION_COOKIE = "ringlog_session";

/**
 * 로그인한 사람만 들어오는 화면을 그리기 전에 서버에서 먼저 확인한다.
 * 세션 쿠키가 아예 없으면 화면을 그리지 않고 곧장 /login으로 보낸다 (빈 화면·로딩 없이).
 * 쿠키가 만료됐거나 틀린 경우는 화면의 로그인 확인((main)/layout.tsx)이 마저 처리한다.
 * 목업 모드는 쿠키를 쓰지 않으니 건너뛴다.
 */
export function proxy(request: NextRequest) {
  if (process.env.NEXT_PUBLIC_API_MODE === "mock") return NextResponse.next();
  if (request.cookies.has(SESSION_COOKIE)) return NextResponse.next();
  return NextResponse.redirect(new URL("/login", request.url));
}

/** (main) 아래 화면들. 로그인·가입·온보딩·시연 화면과 정적 파일은 빼고 */
export const config = {
  matcher: [
    "/",
    "/goals/:path*",
    "/help/:path*",
    "/friends/:path*",
    "/museum/:path*",
    "/mailbox/:path*",
    "/album/:path*",
    "/company/:path*",
    "/customize/:path*",
    "/account/:path*",
    "/admin/:path*",
  ],
};
