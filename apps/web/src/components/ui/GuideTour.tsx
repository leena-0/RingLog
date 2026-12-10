"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { MAILBOX_TAB_EVENT, setTourStep, useTourStep } from "@/lib/tour";
import { Agent } from "./Agent";

interface Step {
  /** 이 설명을 보여 줄 화면. 계속을 누르면 이 화면으로 옮겨 간다 */
  path: string;
  /**
   * 밝게 비춰 줄 곳들. 한 칸(배열)이 스포트라이트 하나이고, 칸 안의 것들을 모두 감싼다.
   * 선택자는 처음 찾은 하나만 쓰고, "all:"을 붙이면 찾은 것 전부를 감싼다. 없으면 전체를 살짝 어둡게만 한다
   */
  spots?: string[][];
  /** 우체통 화면에서 열어 둘 탭 (MAILBOX_TAB_EVENT로 우체통 화면에 알린다) */
  mailboxTab?: "confirm" | "news";
  title: string;
  text: (name: string) => string;
}

const STEPS: Step[] = [
  {
    path: "/",
    title: "반가워요!",
    text: (name) => `저는 링링이에요 🌱\n${name}님의 마을 안내를 맡았어요.\n지금 보이는 건 예시 마을이에요. 같이 한 바퀴 둘러볼까요?`,
  },
  {
    path: "/",
    spots: [[".painted-goal", ".goal-label"]], // 첫 건물과 그 이름표
    title: "목표 하나 = 건물 하나",
    text: () => "Slack 일지 채널에 평소처럼 일지를 쓰면\n제가 알맞은 목표에 이어 붙여요.\n일한 날이 5일 쌓일 때마다 건물이 한 층씩 올라가요.",
  },
  {
    path: "/",
    spots: [[".painted-mailbox"]],
    title: "우체통",
    text: () => "어느 목표의 일지인지 애매한 걸 확인해 달라는 요청과\n주간 리포트·평가 근거 패키지 알림이 여기로 와요.\n새로 오면 Slack 메시지로도 알려 드려요.\n안을 한번 열어 볼까요?",
  },
  {
    path: "/mailbox",
    mailboxTab: "confirm",
    spots: [["#mailbox-tab-confirm"]],
    title: "확인 필요 탭",
    text: () => "어느 목표의 일지인지 제가 헷갈릴 때\n맞는 목표를 골라 달라고 여기서 여쭤봐요.\n골라 주기 전에는 작업일에 넣지 않아요.",
  },
  {
    path: "/mailbox",
    mailboxTab: "news",
    spots: [["#mailbox-tab-news"]],
    title: "소식 탭",
    text: () => "매주 월요일엔 지난주 주간 리포트가,\n분기·반기가 끝나면 평가 근거 패키지가 PDF로 와요.\n정원에 꽃이 핀 소식도 여기서 볼 수 있어요.",
  },
  {
    path: "/",
    spots: [["all:.ring-label"]],
    title: "나이테 = 지난 분기 기록",
    text: () => "분기가 끝나면 섬에 나이테가 하나 늘어요.\n나이테를 누르면 그 분기에 지은 건물과\n그때 핀 꽃을 앨범으로 다시 볼 수 있어요.",
  },
  {
    path: "/",
    spots: [[".painted-garden"]],
    title: "정원",
    text: () => "동료가 해결 노트에서 막힌 일을 풀 때\n내 해결 경험을 골라 참고하면\n내 정원에 꽃이 한 송이 펴요.",
  },
  {
    path: "/",
    spots: [[".painted-me-hit"]],
    title: "내 캐릭터",
    text: () => "마을 가운데 있는 게 바로 나예요.\n캐릭터를 누르면 언제든 사람·모자·옷 색을\n다시 꾸밀 수 있어요.",
  },
  {
    path: "/goals",
    spots: [['.site-nav-link[href="/goals"]']],
    title: "목표 탭",
    text: () => "회사 상위 목표 중 하나를 골라 내 목표를 만들어요.\n내 팀과 회사 전체 목표도 여기서 한눈에 봐요.",
  },
  {
    path: "/help",
    spots: [['.site-nav-link[href="/help"]']],
    title: "해결 노트 탭",
    text: () => "일이 막히면 해결 노트를 써 보세요.\n제가 상황을 정리하고, 비슷한 문제를 해결한\n동료의 경험을 익명으로 찾아 드려요.",
  },
  {
    path: "/friends",
    spots: [['.site-nav-link[href="/friends"]']],
    title: "이웃 마을 탭",
    text: () => "동료들의 마을에 놀러 가서\n방명록에 응원 한마디를 남길 수 있어요.",
  },
  {
    path: "/museum",
    spots: [['.site-nav-link[href="/museum"]']],
    title: "역사 박물관 탭 (준비 중)",
    text: () => "마을은 1년 단위로 새로 생겨요.\n한 해가 끝나면 그해 마을은 역사 박물관에 보관되고,\n내 마을 배경에서도 지난 마을들을 볼 수 있게 할 거예요.",
  },
  {
    path: "/",
    title: "안내는 여기까지!",
    text: () => "이제 내 마을로 가 볼까요?\n목표 탭에서 첫 목표를 만들면 건물이 생겨요.\n안내는 내 계정에서 다시 볼 수 있어요.",
  },
];

const PAD = 10;

/** 잘라 쓰는 그림 조각(svg 안의 svg)은 브라우저가 잘리기 전 그림 크기로 재므로, x·y·너비·높이 속성으로 직접 계산한다 */
function boxOf(el: Element): DOMRect {
  const parent = el.parentElement;
  if (!(el instanceof SVGSVGElement) || !(parent instanceof SVGGraphicsElement)) return el.getBoundingClientRect();
  const m = parent.getScreenCTM();
  if (!m) return el.getBoundingClientRect();
  const { x, y, width, height } = { x: el.x.baseVal.value, y: el.y.baseVal.value, width: el.width.baseVal.value, height: el.height.baseVal.value };
  const pts = [[x, y], [x + width, y], [x, y + height], [x + width, y + height]].map(([px, py]) => new DOMPoint(px, py).matrixTransform(m));
  const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
  return new DOMRect(Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
}

/**
 * 화면에 실제로 보이는 테두리. 마을 그림은 스프라이트 시트 전체를 <image>로 깔고 잘라 쓰므로
 * 묶음(g)의 상자가 그림보다 훨씬 크게 잡힌다. 그래서 잘라 보이는 조각(svg)·바로 아래 통그림(image)·그림자·글자만 합친다.
 */
function visibleBox(el: Element): DOMRect | null {
  const parts = el instanceof SVGGElement ? [...el.querySelectorAll(":scope > image, svg, ellipse, text")] : [el];
  const rects = parts.map(boxOf).filter((r) => r.width > 0 && r.height > 0);
  return rects.length ? union(rects) : null;
}

function union(rects: DOMRect[]): DOMRect {
  const left = Math.min(...rects.map((r) => r.left)), top = Math.min(...rects.map((r) => r.top));
  return new DOMRect(left, top, Math.max(...rects.map((r) => r.right)) - left, Math.max(...rects.map((r) => r.bottom)) - top);
}

/** 처음 온 사람에게 링링이가 탭을 옮겨 다니며 말풍선으로 설명한다. 건너뛰기·계속 */
export function GuideTour({ userId, name }: { userId: number; name: string }) {
  const router = useRouter();
  const path = usePathname();
  const step = useTourStep(userId);
  const current = step !== null ? STEPS[step] : undefined;
  const [rects, setRects] = useState<DOMRect[]>([]);
  const next = useRef<HTMLButtonElement>(null);

  // 새로고침 등으로 다른 화면에 있으면 이 단계의 화면으로 데려간다
  useEffect(() => {
    if (current && path !== current.path) router.replace(current.path);
  }, [current, path, router]);

  // 비출 곳의 위치. 화면이 그려지는 중이거나 창 크기가 바뀌면 자리가 달라져서 잠깐씩 다시 잰다
  useEffect(() => {
    if (!current) return;
    const measure = () => {
      const found = (sel: string) => sel.startsWith("all:") ? [...document.querySelectorAll(sel.slice(4))] : [document.querySelector(sel)];
      setRects((current.spots ?? []).flatMap((group) => {
        const boxes = group.flatMap(found).map((el) => (el ? visibleBox(el) : null)).filter((r): r is DOMRect => r !== null);
        return boxes.length ? [union(boxes)] : [];
      }));
    };
    const t = window.setInterval(measure, 250);
    window.addEventListener("resize", measure);
    return () => { window.clearInterval(t); window.removeEventListener("resize", measure); };
  }, [current]);

  useEffect(() => { next.current?.focus(); }, [step]);

  // 우체통 단계: 설명하는 탭을 열어 둔다. 우체통 화면이 늦게 그려지면 첫 알림을 놓치므로 이 단계 동안 잠깐씩 다시 알린다
  // (투어 중에는 어두운 막이 화면을 덮어 사람이 탭을 바꿀 수 없다)
  useEffect(() => {
    const tab = current?.mailboxTab;
    if (!tab || path !== current.path) return;
    const send = () => window.dispatchEvent(new CustomEvent(MAILBOX_TAB_EVENT, { detail: tab }));
    send();
    const t = window.setInterval(send, 300);
    return () => window.clearInterval(t);
  }, [current, path]);

  useEffect(() => {
    if (!current) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setTourStep(userId, null);
      if (path !== "/") router.push("/");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [current, userId, path, router]);

  if (step === null || !current || path !== current.path) return null;
  const last = step === STEPS.length - 1;

  /** 끝나면(건너뛰기 포함) 언제나 내 마을로 */
  const finish = () => {
    setTourStep(userId, null);
    if (path !== "/") router.push("/");
  };
  const go = () => {
    if (last) return finish();
    setTourStep(userId, step + 1);
    const to = STEPS[step + 1].path;
    if (to !== path) router.push(to);
  };

  return (
    <div className="tour-root" role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-text">
      {/* 비출 곳만 뚫린 어두운 막. 막 위를 눌러도 아래 화면은 눌리지 않는다 */}
      {/* 어두운 막에 비출 곳만 구멍을 낸다 (여러 곳도 한 번에). 막 위를 눌러도 아래 화면은 눌리지 않는다 */}
      <svg className="tour-dim" width="100%" height="100%" aria-hidden="true">
        <defs>
          <mask id="tour-holes">
            <rect width="100%" height="100%" fill="#fff" />
            {rects.map((r, i) => <rect key={i} x={r.left - PAD} y={r.top - PAD} width={r.width + PAD * 2} height={r.height + PAD * 2} rx={18} fill="#000" />)}
          </mask>
        </defs>
        <rect width="100%" height="100%" fill="rgb(40 28 16 / .42)" mask="url(#tour-holes)" />
      </svg>
      {rects.map((r, i) => <div key={i} className="tour-spot" style={{ left: r.left - PAD, top: r.top - PAD, width: r.width + PAD * 2, height: r.height + PAD * 2 }} aria-hidden="true" />)}
      <div className="tour-guide">
        <div key={step} className="tour-bubble">
          <p className="tour-kicker">링링이의 안내 · {step + 1}/{STEPS.length}</p>
          <h2 id="tour-title" className="mt-1 text-[17px] font-extrabold text-[#3b3226]">{current.title}</h2>
          <p id="tour-text" className="mt-1.5 whitespace-pre-line text-[14px] leading-6 text-[#5d4a38]">{current.text(name)}</p>
          <div className="mt-3 flex items-center gap-1" aria-hidden="true">
            {STEPS.map((_, i) => <span key={i} className={i === step ? "tour-dot is-on" : i < step ? "tour-dot is-done" : "tour-dot"} />)}
          </div>
          <div className="mt-4 flex items-center justify-end gap-2">
            {!last && <button type="button" className="candy candy-sm candy-white" onClick={finish}>건너뛰기</button>}
            <button ref={next} type="button" className="candy candy-sm candy-wood" onClick={go}>
              {step === 0 ? "좋아요!" : last ? "내 마을 보러 가기 →" : "계속 →"}
            </button>
          </div>
        </div>
        <Agent pose="arms" size={120} className="agent-hop tour-agent" />
      </div>
    </div>
  );
}
