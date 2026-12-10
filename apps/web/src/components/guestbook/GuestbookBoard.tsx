import { ART } from "@/components/village/ArtSprite";

/** guestbook-board.webp 원본 크기 (scripts/art/guestbook.py가 만든다) */
const SRC_W = 480;
const SRC_H = 451;
/** 마을에 그릴 너비. 잔디 안에 쏙 들어가게 */
const WIDTH = 160;
const HEIGHT = WIDTH * SRC_H / SRC_W;
/** 그림 맨 아래 잔디가 밑동보다 이만큼 내려온다 */
const GROUND = 8;

/**
 * 마을 방명록 게시판. 이끼 덮인 나무 아치 아래 코르크판에 쪽지가 꽂힌 그림.
 * 밑동(x, y) 기준이다.
 */
export function GuestbookBoard({ x, y, onOpen, unreadCount = 0, label = true }: { x: number; y: number; /** 없으면 누를 수 없는 장식 (로그인 화면 그림 등) */ onOpen?: () => void; unreadCount?: number; /** false면 아래 "방명록" 글씨를 빼고 그림만 (로그인 화면) */ label?: boolean }) {
  return (
    <g transform={`translate(${x} ${y})`} role={onOpen ? "button" : undefined} tabIndex={onOpen ? 0 : undefined}
      aria-label={onOpen ? "방명록 열기 · 쪽지 읽고 쓰기" : undefined} className="guestbook-sign"
      onClick={onOpen} onKeyDown={(event) => {
        if (onOpen && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); onOpen(); }
      }}>
      <ellipse cx={0} cy={6} rx={70} ry={10} fill="#4d5535" opacity={.16} />
      <g className="guestbook-sign-body">
        <image href={`${ART}/guestbook-board.webp`} x={-WIDTH / 2} y={GROUND - HEIGHT} width={WIDTH} height={HEIGHT} aria-hidden="true" />
      </g>
      {label && <text textAnchor="middle" y={27} fontSize={15} fontWeight={600} fill="#725748">방명록</text>}
      {unreadCount > 0 && <g aria-label={`새 방명록 ${unreadCount}개`} transform={`translate(${WIDTH / 2 - 10} ${GROUND - HEIGHT + 14})`}>
        <circle r={17} fill="#c85f5f" stroke="#fff8e8" strokeWidth={3} />
        <text textAnchor="middle" dominantBaseline="central" fill="white" fontSize={13} fontWeight={700}>{unreadCount > 9 ? "9+" : unreadCount}</text>
      </g>}
    </g>
  );
}
