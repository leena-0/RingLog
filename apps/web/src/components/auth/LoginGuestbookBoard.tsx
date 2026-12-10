import { useId } from "react";
import { ArtSprite } from "@/components/village/ArtSprite";

/**
 * 로그인 화면 섬에 서는 방명록 게시판 (로그인 디자인 #86 당시 그림). 마을의 방명록은 GuestbookBoard를 쓴다.
 * 마을 방명록 게시판. 마을의 그림 건물처럼 수채화 느낌으로: 초록 기와 지붕, 나무 틀, 코르크판에 꽂힌 쪽지, 밑동의 꽃.
 * 밑동(x, y) 기준이고 크기는 예전 게시판과 같다 (잔디 안에 쏙 들어가게).
 */
export function LoginGuestbookBoard({ x, y, onOpen, unreadCount = 0 }: { x: number; y: number; /** 없으면 누를 수 없는 장식 (로그인 화면 그림 등) */ onOpen?: () => void; unreadCount?: number }) {
  const id = useId().replace(/:/g, "");
  const u = (name: string) => `url(#${id}-${name})`;
  return (
    <g transform={`translate(${x} ${y})`} role={onOpen ? "button" : undefined} tabIndex={onOpen ? 0 : undefined}
      aria-label={onOpen ? "방명록 열기 · 포스트잇 읽고 쓰기" : undefined} className="guestbook-sign"
      onClick={onOpen} onKeyDown={(event) => {
        if (onOpen && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); onOpen(); }
      }}>
      <defs>
        <linearGradient id={`${id}-post`} x2="1" y2="0"><stop stopColor="#8a6040" /><stop offset=".4" stopColor="#c4925f" /><stop offset=".75" stopColor="#a87448" /><stop offset="1" stopColor="#7b5335" /></linearGradient>
        <linearGradient id={`${id}-frame`} x2="0" y2="1"><stop stopColor="#d3a46d" /><stop offset=".5" stopColor="#b98450" /><stop offset="1" stopColor="#9b6a3e" /></linearGradient>
        <linearGradient id={`${id}-roof`} x2="0" y2="1"><stop stopColor="#8fae78" /><stop offset=".55" stopColor="#6f8f5e" /><stop offset="1" stopColor="#56734a" /></linearGradient>
        <linearGradient id={`${id}-cork`} x2="0" y2="1"><stop stopColor="#e6c99b" /><stop offset="1" stopColor="#d3b07c" /></linearGradient>
        {/* 붓 자국처럼 가장자리를 살짝 흔들고, 종이·나무 결을 얹는다 */}
        <filter id={`${id}-paint`} x="-10%" y="-10%" width="120%" height="120%">
          <feTurbulence type="fractalNoise" baseFrequency=".06" numOctaves="2" seed="3" result="n" />
          <feDisplacementMap in="SourceGraphic" in2="n" scale="2.2" />
        </filter>
        <filter id={`${id}-grain`} x="0" y="0" width="100%" height="100%">
          <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="8" />
          <feColorMatrix values="0 0 0 0 .45  0 0 0 0 .3  0 0 0 0 .15  0 0 0 .22 0" />
          <feComposite in2="SourceGraphic" operator="in" />
        </filter>
      </defs>
      <ellipse cx={0} cy={6} rx={66} ry={10} fill="#4d5535" opacity={.16} />
      <g transform="scale(.78)">
        <g className="guestbook-sign-body">
          <g filter={u("paint")} strokeLinejoin="round" strokeLinecap="round">
            {/* 기둥 */}
            <path d="M-60 -36 L-61 8 Q-54 14 -47 8 L-47 -36 Z M47 -36 L47 8 Q54 14 61 8 L60 -36 Z" fill={u("post")} stroke="#6e4a2e" strokeWidth={2} />
            {/* 나무 틀 + 코르크판 */}
            <rect x={-80} y={-122} width={160} height={112} rx={10} fill={u("frame")} stroke="#6e4a2e" strokeWidth={2.5} />
            <rect x={-69} y={-111} width={138} height={90} rx={5} fill={u("cork")} stroke="#9b6e43" strokeWidth={1.6} />
            <rect x={-69} y={-111} width={138} height={90} rx={5} fill="#000" filter={u("grain")} />
            {/* 쪽지들 */}
            <g transform="rotate(-8 -38 -74)">
              <rect x={-60} y={-101} width={42} height={44} rx={2} fill="#fff7dc" stroke="#d8c08c" strokeWidth={1.2} />
              <path d="M-53 -86H-26M-53 -77H-30M-53 -68H-34" stroke="#c6ad7c" strokeWidth={1.6} />
              <circle cx={-39} cy={-98} r={3.6} fill="#d9605a" stroke="#a8433f" strokeWidth={1} />
            </g>
            <g transform="rotate(6 14 -76)">
              <rect x={-6} y={-102} width={40} height={40} rx={2} fill="#f8d9de" stroke="#dfb0b8" strokeWidth={1.2} />
              <path d="M14 -76 C6 -84 -2 -76 6 -70 L14 -63 L22 -70 C30 -76 22 -84 14 -76 Z" fill="#e8869b" />
              <circle cx={14} cy={-99} r={3.6} fill="#6f8f5e" stroke="#4e6644" strokeWidth={1} />
            </g>
            <g transform="rotate(-4 50 -58)">
              <rect x={36} y={-80} width={28} height={40} rx={2} fill="#dfeccd" stroke="#b5c99a" strokeWidth={1.2} />
              <path d="M41 -66H59M41 -58H55" stroke="#9cb581" strokeWidth={1.6} />
              <circle cx={50} cy={-77} r={3.2} fill="#e5b850" stroke="#b58c2e" strokeWidth={1} />
            </g>
            <g transform="rotate(5 -20 -38)">
              <rect x={-34} y={-50} width={30} height={22} rx={2} fill="#fff1c4" stroke="#dcc483" strokeWidth={1.2} />
              <path d="M-29 -40H-10" stroke="#c9b06e" strokeWidth={1.5} />
            </g>
            {/* 초록 기와 지붕 (마을 건물 지붕색) */}
            <path d="M-94 -118 L-70 -146 Q0 -156 70 -146 L94 -118 Q0 -126 -94 -118 Z" fill={u("roof")} stroke="#3f5a36" strokeWidth={2.5} />
            <path d="M-80 -132 Q0 -142 80 -132 M-87 -124 Q0 -133 87 -124" fill="none" stroke="#aac79a" strokeWidth={2} opacity={.7} />
            {[-60, -36, -12, 12, 36, 60].map((sx) => <path key={sx} d={`M${sx} -147 L${sx * 1.12} -121`} stroke="#4e6b43" strokeWidth={1.6} opacity={.55} />)}
            <path d="M-96 -117 Q0 -125 96 -117" fill="none" stroke="#3f5a36" strokeWidth={4} />
            {/* 지붕 위 작은 새싹 */}
            <path d="M0 -152 L0 -164" stroke="#5f8a4b" strokeWidth={2.5} />
            <path d="M0 -162 C-10 -172 -18 -164 -14 -158 C-8 -156 -3 -158 0 -162 Z M0 -162 C10 -172 18 -164 14 -158 C8 -156 3 -158 0 -162 Z" fill="#8cc06c" stroke="#4e7a3c" strokeWidth={1.2} />
            {/* 기둥 밑 풀 */}
            <path d="M-70 8 Q-80 -6 -74 -12 Q-66 -6 -64 4 Q-64 -14 -56 -16 Q-50 -8 -58 8 M56 8 Q58 -10 66 -12 Q74 -4 62 8 Q80 -4 82 4 Q78 12 58 12" fill="#8faf63" stroke="#5f7d3e" strokeWidth={1.2} />
          </g>
          {/* 밑동의 꽃 (마을 꽃 그림) */}
          <g className="painted-flower"><ArtSprite cell={14} x={-92} y={-30} width={34} height={34} /></g>
          <g className="painted-flower" style={{ animationDelay: "-1.4s" }}><ArtSprite cell={14} x={62} y={-26} width={28} height={28} /></g>
        </g>
      </g>
      <text textAnchor="middle" y={27} fontSize={15} fontWeight={600} fill="#725748">방명록</text>
      {unreadCount > 0 && <g aria-label={`새 방명록 ${unreadCount}개`} transform="translate(62 -116)">
        <circle r={17} fill="#c85f5f" stroke="#fff8e8" strokeWidth={3} />
        <text textAnchor="middle" dominantBaseline="central" fill="white" fontSize={13} fontWeight={700}>{unreadCount > 9 ? "9+" : unreadCount}</text>
      </g>}
    </g>
  );
}
