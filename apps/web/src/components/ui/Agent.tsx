import Image from "next/image";

/** 그림 파일과 크기. 원본 일러스트에서 배경을 지우고 줄인 것 */
const POSES = {
  /** 얼굴 + 팔. 로딩 화면 */
  arms: { src: "/art/agent/agent-arms.webp", width: 360, height: 367 },
  /** 얼굴 + 팔을 작게. 해결 노트 대화창 */
  avatar: { src: "/art/agent/agent-avatar.webp", width: 96, height: 98 },
  /** 안전모를 쓴 전신. 페이지를 찾지 못할 때 */
  hardhat: { src: "/art/agent/agent-hardhat.webp", width: 480, height: 539 },
} as const;

export type AgentPose = keyof typeof POSES;

/** Ringtopia AI 도우미 '나이테'. 그루터기 단면에 새싹이 난 캐릭터 */
export function Agent({ pose = "arms", size, alt, className }: {
  pose?: AgentPose; /** 가로 px */ size: number; alt?: string; className?: string;
}) {
  const p = POSES[pose];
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
    />
  );
}
