"use client";

/** 목표 상세 화면 버튼 줄의 삭제 확인 상자 */
export function DeleteGoalConfirm({ shared, pending, error, onCancel, onDelete }: {
  shared: boolean; pending: boolean; error: unknown; onCancel: () => void; onDelete: () => void;
}) {
  return (
    <div role="alertdialog" aria-labelledby="delete-title" className="w-full rounded-2xl border border-[#ecc9c4] bg-[#fff6f3] p-4">
      <p id="delete-title" className="font-bold text-[#7a3b33]">이 목표를 지울까요?</p>
      <p className="mt-1 text-sm leading-relaxed text-[#8a6a5f]">
        건물과 층수가 사라져요. 일지는 남고 이 목표와의 연결만 지워져요.{shared ? " 함께 짓는 동료의 마을에서도 사라져요." : ""} 되돌릴 수 없어요.
      </p>
      {error ? <p role="alert" className="mt-2 text-sm text-[#a2574a]">{error instanceof Error ? error.message : "지우지 못했어요"}</p> : null}
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" className="candy candy-white w-32" onClick={onCancel}>취소</button>
        <button type="button" className="candy candy-danger w-32" disabled={pending} onClick={onDelete}><svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" /></svg>{pending ? "지우는 중…" : "삭제하기"}</button>
      </div>
    </div>
  );
}
