import type { ElementType, ReactNode } from "react";

/** 섬 뿌리에 겹쳐 놓는 작은 황금빛 마을 이름 현판. */
export function VillageNameplate({ name, owner, as: Tag = "h1", children }: {
  name: string; owner?: string; as?: ElementType; children?: ReactNode;
}) {
  return (
    <div className="village-nameplate">
      <div className="village-nameplate-board">
        <span className="village-nameplate-screw" aria-hidden="true" />
        <Tag className="village-nameplate-name">{name}</Tag>
        <span className="village-nameplate-screw" aria-hidden="true" />
      </div>
      {owner && <span className="village-nameplate-owner">{owner}</span>}
      {children && <p className="village-nameplate-sub">{children}</p>}
    </div>
  );
}
