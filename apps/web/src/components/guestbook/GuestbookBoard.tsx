import { useId } from "react";

/** Warm timber and paper, scaled to sit entirely inside the meadow. */
export function GuestbookBoard({ x, y, onOpen, unreadCount = 0 }: { x: number; y: number; onOpen: () => void; unreadCount?: number }) {
  const id = useId().replace(/:/g, "");
  return (
    <g transform={`translate(${x} ${y})`} role="button" tabIndex={0}
      aria-label="방명록 열기 · 포스트잇 읽고 쓰기" className="guestbook-sign"
      onClick={onOpen} onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onOpen(); }
      }}>
      <defs>
        <linearGradient id={`${id}-wood`} x2="1" y2="0"><stop stopColor="#987044" /><stop offset=".35" stopColor="#d2aa70" /><stop offset=".7" stopColor="#ba905b" /><stop offset="1" stopColor="#8c663f" /></linearGradient>
        <linearGradient id={`${id}-roof`} x2="0" y2="1"><stop stopColor="#c6a276" /><stop offset=".45" stopColor="#a78358" /><stop offset="1" stopColor="#79613f" /></linearGradient>
        <linearGradient id={`${id}-paper`} x2=".2" y2="1"><stop stopColor="#fff4cc" /><stop offset="1" stopColor="#e6d4a0" /></linearGradient>
      </defs>
      <ellipse cx={0} cy={7} rx={67} ry={9} fill="#697049" opacity={.18} />
      <g transform="scale(.78)">
        <g className="guestbook-sign-body">
          <path d="M-57-40L-59 9Q-53 15-47 9L-46-40M47-40L48 9Q54 15 60 9L59-40" fill={`url(#${id}-wood)`} stroke="#9c774b" strokeWidth={1.5} />
          <rect x={-78} y={-121} width={156} height={109} rx={7} fill={`url(#${id}-wood)`} stroke="#987347" strokeWidth={2} />
          <rect x={-68} y={-111} width={136} height={88} rx={3} fill="#be9e70" stroke="#a38054" strokeWidth={2} />
          <path d="M-64-84H64M-64-55H64M-71-116V-18M72-116V-18" stroke="#e0c18a" strokeWidth={1.5} opacity={.5} />
          <path d="M-89-119L-66-143Q0-149 66-143L89-119Z" fill={`url(#${id}-roof)`} stroke="#8d704a" strokeWidth={2} strokeLinejoin="round" />
          <path d="M-47-142L-58-121M-10-145L-14-121M27-145L31-121M61-141L73-121" stroke="#e0c49a" strokeWidth={2.5} opacity={.7} />
          <path d="M-88-119Q0-114 88-119" fill="none" stroke="#735e40" strokeWidth={4} strokeLinecap="round" />
          <g transform="rotate(-7 -38 -80)"><path d="M-58-101H-19V-61L-28-54H-58Z" fill={`url(#${id}-paper)`} /><path d="M-28-54V-63H-19" fill="#cab77f" /><path d="M-50-86H-28M-50-77H-32" stroke="#b6a173" strokeWidth={1.5} /><circle cx={-39} cy={-98} r={2.5} fill="#ba8264" /></g>
          <g transform="rotate(5 21 -76)"><path d="M-7-97H40V-50H-7Z" fill="#f2dfbd" /><path d="M2-80H29M2-70H23" stroke="#bca785" strokeWidth={1.5} /><circle cx={16} cy={-94} r={2.5} fill="#889263" /></g>
          <path d="M42-76H62V-38H36V-69Z" fill="#dce2b6" />
          <path d="M-69 8Q-85-2-78-10Q-65-9-64 4Q-66-17-57-17Q-51-10-61 9M56 10Q60-8 69-7Q77 1 61 11Q80-1 82 6Q79 15 58 13" fill="#8e9e59" />
          <path d="M-65 8L-75-5M60 10L69 0" stroke="#b4c37a" strokeWidth={2} />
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
