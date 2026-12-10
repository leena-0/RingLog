"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import Image from "next/image";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type ReactNode } from "react";
import { Avatar } from "@/components/ui/Avatar";
import { ART, ArtSprite, FloorArt, PaintedCharacter } from "@/components/village/ArtSprite";
import { GuestbookBoard } from "@/components/guestbook/GuestbookBoard";
import { LandBackdrop } from "@/components/village/LandBackdrop";
import { FLOOR_HEIGHT, GROUND_HEIGHT, PaintedCrane } from "@/components/village/PaintedBuilding";
import { landOf } from "@/lib/customize";
import { api, API_MODE } from "@/lib/api";

/** 백엔드 Slack 로그인·봇 설치 콜백이 /login?error=<code>로 보낸다 (app/routers/auth.py, workspaces.py) */
const SLACK_ERRORS: Record<string, string> = {
  slack_cancelled: "Slack 로그인을 취소했어요.",
  slack_failed: "Slack 로그인에 실패했어요. 잠시 후 다시 시도해 주세요.",
  other_workspace: "Ringtopia 봇이 설치된 워크스페이스의 Slack 계정으로 로그인해 주세요. 우리 회사에서 처음 쓰면 아래에서 봇을 먼저 설치해 주세요.",
  not_allowed: "게스트나 비활성 Slack 계정은 쓸 수 없어요.",
  inactive: "사용할 수 없는 계정이에요. 관리자에게 문의해 주세요.",
  install_cancelled: "봇 설치를 취소했어요.",
  install_failed: "봇 설치에 실패했어요. 잠시 후 다시 시도해 주세요.",
  enterprise_install: "조직(Enterprise Grid) 전체 설치는 아직 지원하지 않아요. 워크스페이스 하나에 설치해 주세요.",
};

const QUIET_ERRORS = new Set(["slack_not_configured", "state_mismatch"]);

/** Slack 워크스페이스 ID (T...) */
const TEAM_ID = /^[TE][A-Z0-9]{2,30}$/;

export default function LoginPage() {
  return (
    <main className="login-stage relative isolate min-h-dvh overflow-hidden">
      <LandBackdrop land={landOf("forest")} />
      <LoginScene />
      {/* 앞쪽 캐릭터: 왼쪽 여자, 오른쪽 남자 */}
      <Hero person="girl2" kind="blossom" outfit="mint" className="login-sway bottom-[-3%] left-[-3%] w-[min(38vw,380px)]" />
      <Hero person="boy1" kind="acorn" outfit="lemon" className="login-sway bottom-[-3%] right-[-3%] w-[min(38vw,380px)] [animation-delay:-1.3s]" />
      <div className="relative z-10 flex min-h-dvh flex-col items-center justify-between px-6 pb-safe pt-safe">
        <div className="mt-[4vh] text-center">
          <h1 className="login-pop mx-auto w-fit drop-shadow-[0_4px_0_rgb(255_255_255_/_.6)]">
            <Image src="/ringtopia-logo-brown.png" alt="Ringtopia" width={2172} height={724} className="h-auto w-[min(80vw,500px)]" priority unoptimized />
          </h1>
          <p className="login-ribbon mt-3">오늘의 업무가 <b>나의 역사</b>로 쌓이는 마을</p>
          <p className="login-sub mt-1.5">업무일지를 목표와 이어 건물과 나이테로 키우고,<br className="sm:hidden" /> 내 성장과 기여를 한눈에 돌아봐요</p>
        </div>
        <LoginCard>
          <Suspense fallback={null}>{API_MODE === "live" ? <LiveLogin /> : <DemoLogin />}</Suspense>
        </LoginCard>
      </div>
    </main>
  );
}

/**
 * 가운데 입장 카드. 틀 그림(login-card.webp: 현판·담쟁이·버섯·링링이)은 globals.css .login-card::before가
 * 9칸 나누기로 깐다. 위·아래 장식은 그대로 두고 가운데 띠만 세로로 반복해 내용이 길어도 그림이 늘어나지 않는다.
 */
function LoginCard({ children }: { children: ReactNode }) {
  return (
    <section aria-labelledby="login-card-title" className="login-card mb-[3vh] mt-4">
      <h2 id="login-card-title" className="login-card-title">Ringtopia 마을 입장하기</h2>
      <p className="login-card-sub">오늘의 업무를 기록하러 가볼까요?</p>
      <div className="mt-3 flex flex-col gap-2.5">{children}</div>
    </section>
  );
}

/** 앞쪽에 크게 서는 마을 캐릭터 (마을과 같은 그림·모자·옷 색) */
function Hero({ person, kind, outfit, className }: { person: string; kind: string; outfit: string; className: string }) {
  return (
    <svg viewBox="-50 -100 100 100" aria-hidden="true" className={`pointer-events-none absolute z-[5] h-auto drop-shadow-[0_10px_14px_rgb(80_60_30_/_.25)] ${className}`}>
      <PaintedCharacter person={person} kind={kind} outfitId={outfit} x={0} y={0} size={100} />
    </svg>
  );
}

/** 목표를 세우면 짓는 건물 (마을과 같은 층 그림). building이면 꼭대기에 뼈대와 크레인이 서고 공사 중 */
function GoalBuilding({ x, y, variant, floors, building = false, scale = 2 }: { x: number; y: number; variant: number; floors: number; building?: boolean; scale?: number }) {
  const top = -GROUND_HEIGHT - (floors - 1) * FLOOR_HEIGHT;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <ellipse cx={0} cy={2} rx={58} ry={12} fill="#4d5535" opacity={0.16} />
      <FloorArt variant={variant} part={0} x={-49} y={-GROUND_HEIGHT} width={98} height={GROUND_HEIGHT} />
      {Array.from({ length: floors - 1 }, (_, i) => <FloorArt key={i} variant={variant} part={1} x={-49} y={-GROUND_HEIGHT - (i + 1) * FLOOR_HEIGHT} width={98} height={FLOOR_HEIGHT + 1} />)}
      {building
        ? <><ArtSprite cell={4} x={-54} y={top - 48} width={108} height={51} /><PaintedCrane x={67} baseY={0} topY={top - 70} active /></>
        : <FloorArt variant={variant} part={2} x={-55} y={top - 34} width={110} height={36} />}
    </g>
  );
}

/** 멀리 떠 있는 작은 섬 [x, y, 너비, 지연 초]. 왼쪽엔 방명록, 오른쪽엔 우체통 */
const ISLETS = [[30, 230, 360, 0], [1520, 170, 340, -2]] as const;

/** 작은 섬 위 물건. (cx, base)는 섬 잔디 가운데 바닥, w는 섬 너비 */
function IsletProp({ i, cx, base, w }: { i: number; cx: number; base: number; w: number }) {
  const k = w / 360;
  if (i === 0) return <g transform={`translate(${cx} ${base}) scale(${1.2 * k})`}><GuestbookBoard x={0} y={0} /></g>;
  return <g><ArtSprite cell={11} x={cx - 62 * k} y={base - 160 * k} width={124 * k} height={152 * k} /></g>;
}

/** 마을 그림과 같은 납작한 반투명 구름 (타원 셋). (x, y)는 구름 밑 가운데, s는 크기 */
function Cloud({ x, y, s, delay = 0 }: { x: number; y: number; s: number; delay?: number }) {
  return (
    <g className="painted-clouds" style={{ animationDelay: `${delay}s` }}>
      <g transform={`translate(${x} ${y}) scale(${s})`} fill="#fff" opacity={0.65}>
        <ellipse cx={0} cy={0} rx={70} ry={17} /><ellipse cx={-30} cy={-10} rx={27} ry={22} /><ellipse cx={12} cy={-16} rx={35} ry={29} />
      </g>
    </g>
  );
}

/** 하늘 구름 [x, y, 크기, 지연 초]. 로고 자리는 비운다 */
const CLOUDS = [[300, 120, 2.2, 0], [1640, 150, 2, -5], [1380, 70, 1.2, -8], [560, 60, 1.1, -3]] as const;

/** 화면 전체 그림: 하늘에 뜬 큰 나이테 섬 위에 목표 건물이 서고, 작은 섬 둘(방명록·우체통)이 둥실 뜬다 */
function LoginScene() {
  return (
    <svg viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 -z-0 h-full w-full" aria-hidden="true">
      <defs>
        <radialGradient id="login-glow"><stop offset="0" stopColor="#fff8dc" stopOpacity=".7" /><stop offset=".6" stopColor="#fff1c8" stopOpacity=".2" /><stop offset="1" stopColor="#fff1c8" stopOpacity="0" /></radialGradient>
      </defs>
      <ellipse cx={960} cy={640} rx={900} ry={520} fill="url(#login-glow)" />
      {CLOUDS.map(([x, y, sc, delay]) => <Cloud key={`${x}-${y}`} x={x} y={y} s={sc} delay={delay} />)}
      {/* 멀리 뜬 작은 섬들 */}
      {ISLETS.map(([x, y, w, delay], i) => (
        <g key={`${x}-${y}`} className="login-float" style={{ animationDelay: `${delay}s`, animationDuration: "7s" }}>
          <image href={`${ART}/island-rings.webp`} x={x} y={y} width={w} height={w * 2 / 3} />
          <IsletProp i={i} cx={x + w * 0.5} base={y + w * 0.27} w={w} />
        </g>
      ))}
      {/* 로고 자리를 비우려고 큰 섬은 조금 아래에 둔다 */}
      <g transform="translate(0 150)"><g className="login-float">
        <image href={`${ART}/island-rings.webp`} x={300} y={330} width={1320} height={880} />
        {/* 뒷줄 */}
        <ArtSprite cell={15} x={430} y={380} width={190} height={190} />
        <ArtSprite cell={15} x={1300} y={390} width={180} height={180} />
        <GoalBuilding x={680} y={600} variant={0} floors={3} />
        <GoalBuilding x={960} y={575} variant={1} floors={3} building />
        <GoalBuilding x={1240} y={600} variant={2} floors={2} />
        {[[640, 770], [1260, 760]].map(([x, y], i) => (
          <g key={i} className="painted-flower" style={{ animationDelay: `${-i * 0.7}s` }}><ArtSprite cell={14} x={x} y={y} width={56} height={56} /></g>
        ))}
        <PaintedCharacter person="girl1" kind="sprout" outfitId="pink" worker x={560} y={650} size={90} active />
        <PaintedCharacter person="boy2" kind="mushroom" outfitId="sky" worker x={1370} y={660} size={84} active />
      </g></g>
    </svg>
  );
}

function LiveLogin() {
  const params = useSearchParams() ?? new URLSearchParams();
  const slackError = params.get("error");
  // 보여 주지 않는 오류: 서버에 Slack 설정이 없을 때, 로그인 요청이 만료됐을 때(그냥 다시 누르면 된다)
  const errorMessage = slackError && !QUIET_ERRORS.has(slackError) ? (SLACK_ERRORS[slackError] ?? SLACK_ERRORS.slack_failed) : null;
  const installed = params.get("installed") === "1";
  const team = params.get("team");
  const loginTeam = team && TEAM_ID.test(team) ? team : null;

  return (
    <>
      {installed && (
        <p role="status" className="rounded-xl border border-[var(--color-leaf-line)] bg-[var(--color-leaf-soft)]/95 px-4 py-3 text-[14px] leading-relaxed">
          Ringtopia 봇을 설치했어요. 설치한 Slack 계정으로 시작하면 우리 회사 관리자가 되고, 마을 꾸미기에서 업무일지 채널을 정할 수 있어요.
        </p>
      )}
      {errorMessage && <p role="alert" className="login-alert">{errorMessage}</p>}
      <a href={api.slackLoginUrl(loginTeam)} className="slack-login">
        <SlackMark />
        Slack으로 로그인
      </a>
      <a href={api.slackInstallUrl()} className="login-link"><span aria-hidden="true" className="login-link-info">i</span>처음이신가요 · 우리 회사 Slack에 설치하기</a>
    </>
  );
}

function DemoLogin() {
  const router = useRouter();
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["demoUsers"], queryFn: api.listDemoUsers });

  const pick = async (id: number) => {
    await api.loginAs(id);
    qc.clear();
    router.replace("/");
  };

  return (
    <>
      <p className="text-center text-[13px] text-[#6b5440]">시연용 사용자를 골라 주세요</p>
      {users.data?.map((u) => (
        <button key={u.id} type="button" onClick={() => pick(u.id)} className="candy candy-white w-full !justify-start">
          <Avatar name={u.name} id={u.id} color={u.color} size={34} />
          <span className="flex-1 text-left">{u.name}</span>
          <span className="text-[12px] text-ink-soft font-[family-name:var(--font-body)]">{u.slackUserId ? "Slack 연결됨" : "Slack 미연결"}</span>
        </button>
      ))}
      <Link href="/demo" className="login-link mt-1">시연 도구: Slack 일지 올려 보기</Link>
    </>
  );
}

/**
 * Slack 로고 (public/brand/slack-mark.png). 파일을 못 불러오면 자리를 비운다.
 */
const SLACK_MARK = "/brand/slack-mark.png";
function SlackMark() {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const img = new window.Image();
    img.onload = () => setReady(true);
    img.src = SLACK_MARK;
  }, []);
  // eslint-disable-next-line @next/next/no-img-element
  return ready ? <img src={SLACK_MARK} alt="" width={24} height={24} className="size-6" /> : null;
}
