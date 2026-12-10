import Link from "next/link";
import type { ReactNode } from "react";
import { Agent } from "./Agent";
import { ArtSprite } from "../village/ArtSprite";

const DEFAULT_MESSAGE = <>찾는 페이지가 없거나 주소가 바뀌었어요.<br />마을로 돌아가서 다시 찾아볼까요?</>;

/** 없는 주소·없는 항목: 안전모를 쓴 AI 도우미가 공사장 앞에 서 있다 */
export function NotFoundScene({ message = DEFAULT_MESSAGE, kicker = "404 · UNDER CONSTRUCTION" }: { message?: ReactNode; /** 제목 위 작은 영문 글씨 */ kicker?: string }) {
  return (
    <div className="flex w-full flex-col items-center px-5 py-10 text-center">
      <div className="relative w-full max-w-[560px]">
        <svg viewBox="0 0 560 300" className="w-full" aria-hidden="true">
          {/* 땅 */}
          <ellipse cx="280" cy="268" rx="262" ry="26" fill="#e8dcc4" />
          <ellipse cx="280" cy="264" rx="230" ry="18" fill="#dfe8d2" />
          {/* 공사 부지·자재 */}
          <ArtSprite rect={[948, 60, 295, 230]} x={14} y={146} width={180} height={140} />
          <ArtSprite rect={[320, 670, 295, 210]} x={336} y={214} width={84} height={60} />
          {/* 크레인: 팔을 뒤집어 부지 쪽으로 뻗는다 */}
          <ArtSprite rect={[690, 325, 190, 290]} x={420} y={100} width={110} height={168} />
          <g transform="translate(830 0) scale(-1 1)">
            <ArtSprite rect={[905, 395, 349, 135]} x={285} y={18} width={260} height={100} />
          </g>
          <g className="anim-swing"><ArtSprite rect={[105, 625, 100, 290]} x={302} y={72} width={30} height={87} /></g>
          {/* 공사 중 차단막 */}
          <g transform="translate(40 236) scale(0.8)">
            <rect x="6" y="18" width="6" height="40" rx="2" fill="#8a6a4a" />
            <rect x="108" y="18" width="6" height="40" rx="2" fill="#8a6a4a" />
            <clipPath id="nf-bar"><rect x="0" y="0" width="120" height="26" rx="6" /></clipPath>
            <g clipPath="url(#nf-bar)">
              <rect x="0" y="0" width="120" height="26" fill="#f5c64f" />
              {[-20, 4, 28, 52, 76, 100, 124].map((x) => <path key={x} d={`M${x} 26 L${x + 12} 26 L${x + 26} 0 L${x + 14} 0 Z`} fill="#4b3a2c" />)}
            </g>
            <rect x="0" y="0" width="120" height="26" rx="6" fill="none" stroke="#7a5a3a" strokeWidth="2" />
          </g>
        </svg>
        <Agent pose="hardhat" size={150} alt="안전모를 쓴 AI 도우미" className="absolute bottom-[4%] left-[33%] w-[27%]" />
      </div>
      <p className="detail-kicker mt-4">{kicker}</p>
      <h1 className="mt-2 font-[family-name:var(--font-display)] text-[26px] font-bold text-[#3b3226] sm:text-[30px]">이 길은 아직 공사 중이에요</h1>
      <p className="mt-2 text-[15px] leading-relaxed text-ink-soft">{message}</p>
      <Link href="/" className="candy candy-mint mt-6">내 마을로 돌아가기</Link>
    </div>
  );
}

