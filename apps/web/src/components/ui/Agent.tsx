import Image from "next/image";
import { preload } from "react-dom";

/** 그림 파일과 크기. 원본 일러스트에서 배경을 지우고 줄인 것 */
const POSES = {
  /** 팔·다리가 달린 전신. 로딩 화면, 안내 가이드, 말풍선 (scripts/art/agent.py) */
  arms: { src: "/art/agent/agent-ringring.webp", width: 360, height: 404 },
  /** 같은 전신을 작게. 해결 노트 대화창 */
  avatar: { src: "/art/agent/agent-ringring-avatar.webp", width: 96, height: 108 },
  /** 시무룩한 링링이(눈썹이 처지고 눈물 한 방울, 두 팔을 내림). 해결 경험을 찾지 못했을 때 */
  sad: { src: "/art/agent/agent-ringring-sad.webp", width: 360, height: 414 },
  /** 신난 링링이(두 팔을 들고 반짝이). 동료 해결 경험을 찾았을 때 */
  excited: { src: "/art/agent/agent-ringring-excited.webp", width: 360, height: 373 },
  /** 안전모를 쓴 전신. 페이지를 찾지 못할 때 */
  hardhat: { src: "/art/agent/agent-hardhat.webp", width: 480, height: 539 },
} as const;

export type AgentPose = keyof typeof POSES;

/** 그림을 미리 받아 둔다. 로딩 화면이 뜰 때 배경만 먼저 보이지 않게 */
export function preloadAgent(pose: AgentPose) {
  preload(POSES[pose].src, { as: "image", fetchPriority: "high" });
}

/** Ringtopia AI 도우미 '나이테'. 그루터기 단면에 새싹이 난 캐릭터 */
export function Agent({ pose = "arms", size, alt, className, priority = false }: {
  pose?: AgentPose; /** 가로 px */ size: number; alt?: string; className?: string;
  /** 로딩 화면처럼 배경과 함께 바로 보여야 할 때: 그림을 미리 받아 둔다 */
  priority?: boolean;
}) {
  const p = POSES[pose];
  if (priority) preloadAgent(pose);
  return (
    <Image
      src={p.src}
      width={size}
      height={Math.round((size * p.height) / p.width)}
      alt={alt ?? ""}
      aria-hidden={alt ? undefined : true}
      className={className}
      draggable={false}
      loading="eager"
      fetchPriority={priority ? "high" : undefined}
      unoptimized
    />
  );
}
