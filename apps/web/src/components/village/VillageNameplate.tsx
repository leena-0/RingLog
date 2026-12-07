import type { ElementType, ReactNode } from "react";

/**
 * 마을 이름 표지판: 섬 아래에 놓인 작은 명패.
 * 방명록 게시판과 같은 나무색을 써서 마을 안의 소품처럼 보이게 한다.
 */
export function VillageNameplate({ name, owner, as: Tag = "h1", children }: {
  name: string; owner?: string; as?: ElementType; children?: ReactNode;
}) {
  return (
    <div className="village-nameplate">
      <div className="village-nameplate-board">
        <Tag className="village-nameplate-name">{name}</Tag>
        {owner && <span className="village-nameplate-owner">{owner}</span>}
      </div>
      {children && <p className="village-nameplate-sub">{children}</p>}
    </div>
  );
}
