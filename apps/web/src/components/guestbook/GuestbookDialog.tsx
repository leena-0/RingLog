"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { keys } from "@/lib/hooks/queries";
import { ErrorBox, Loading } from "@/components/ui/States";

/** 메모 종이 색: 채도를 낮춘 아이보리·모래·세이지·장밋빛·안개 */
const colors = ["#fbf6ea", "#f4ead8", "#e9eedf", "#f5e6e1", "#e9ecef"];

export function GuestbookDialog({ userId, villageName, open, onClose, isOwner = false }: {
  userId: number; villageName: string; open: boolean; onClose: () => void; isOwner?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const [writing, setWriting] = useState(false);
  const [text, setText] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const qc = useQueryClient();
  const book = useQuery({ queryKey: ["guestbook", userId], queryFn: () => api.guestbook(userId), enabled: open });
  const write = useMutation({
    mutationFn: () => api.signGuestbook(userId, text.trim()),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["guestbook", userId] });
      setText(""); setWriting(false); setAnnouncement("방명록에 포스트잇을 붙였어요.");
    },
  });

  useEffect(() => {
    const el = dialog.current;
    if (open && el && !el.open) el.showModal();
    if (!open && el?.open) el.close();
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = previous; };
  }, [open]);
  useEffect(() => { if (writing) input.current?.focus(); }, [writing]);

  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="guestbook-title" className="guestbook-dialog"
      onClick={event => { if (event.target === event.currentTarget) dialog.current?.close(); }}>
      <div className="guestbook-wall">
        <header className="guestbook-heading">
          <div className="guestbook-title-card">
            <span className="sticky-tape" aria-hidden="true" />
            <h2 id="guestbook-title" className="text-[22px] font-bold text-[#3b3226]">{villageName}의 방명록</h2>
            <p className="mt-1 text-[13.5px] leading-6 text-[#6b5a46]">잠깐 들른 마음을, 한 장의 메모에 담아 주세요.</p></div>
          <button type="button" autoFocus className="candy candy-white candy-icon shrink-0" onClick={() => dialog.current?.close()} aria-label="방명록 닫기">
            <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M6 6l12 12M18 6 6 18" /></svg>
          </button>
        </header>
        <p role="status" className="sr-only">{announcement}</p>
        {open && isOwner && book.isSuccess && !book.isFetching && <GuestbookReadReceipt key={book.dataUpdatedAt} />}
        <div className="guestbook-board">
        <div className="guestbook-cork">
        <div className="guestbook-notes">
          {/* 새 포스트잇 붙이기 칸: 늘 맨 앞. 따로 '포스트잇 남기기' 버튼을 두지 않는다 */}
          {!writing && book.isSuccess && <button type="button" className="sticky-note sticky-empty" onClick={() => { setWriting(true); setAnnouncement(""); }}>
            <span className="sticky-plus" aria-hidden="true">＋</span>
            <span className="mt-3.5 block font-semibold text-[#5d4a38]">{book.data.length === 0 ? "첫 번째 인사를 기다려요" : "메모 남기기"}</span>
            <span className="mt-1.5 block text-sm">{book.data.length === 0 ? "여기에 메모를 붙여 볼까요?" : "눌러서 한마디 남겨 주세요"}</span>
          </button>}
          {writing && <form className="sticky-note sticky-compose" onSubmit={event => {
            event.preventDefault(); if (text.trim() && !write.isPending) write.mutate();
          }}>
            <span className="sticky-tape" aria-hidden="true" />
            <label htmlFor="guestbook-message" className="text-sm font-bold">마음 한 장 남기기</label>
            <textarea ref={input} id="guestbook-message" value={text} onChange={event => setText(event.target.value)}
              maxLength={500} required disabled={write.isPending} placeholder="오늘도 멋진 마을이네요. 잘 보고 가요!" />
            <p className="text-xs text-[#8b784d]">방문한 동료들에게 공개돼요 · {text.length}/500</p>
            <div className="mt-4 flex justify-end gap-3">
              <button type="button" disabled={write.isPending} onClick={() => setWriting(false)} className="candy candy-white">접어 두기</button>
              <button disabled={!text.trim() || write.isPending} className="candy candy-wood">{write.isPending ? "붙이는 중…" : "붙이기"}</button>
            </div>
            {write.error && <ErrorBox error={write.error} inline />}
          </form>}
          {book.data?.map(entry => {
            const hash = [...entry.id].reduce((sum, char) => sum + char.charCodeAt(0), 0);
            return <article key={entry.id} className="sticky-note" style={{ backgroundColor: colors[hash % colors.length], rotate: `${(hash % 5 - 2) * .4}deg` }}>
              <span className="sticky-tape" aria-hidden="true" />
              <p className="sticky-message">{entry.text}</p>
              <footer className="mt-5 flex flex-wrap items-end justify-between gap-2 border-t border-black/[.06] pt-3 text-xs">
                <strong className="text-sm">From. {entry.authorName}</strong>
                <time dateTime={entry.createdAt}>{new Date(entry.createdAt).toLocaleDateString("ko-KR")}</time>
              </footer>
            </article>;
          })}
        </div>
        {book.isPending && <Loading label="메모를 모으는 중" />}
        </div>
        {book.error && <ErrorBox error={book.error} onRetry={() => book.refetch()} />}
        <p className="pb-5 text-center text-[12.5px] font-semibold text-[#5d4a38]">서로의 하루에 작은 응원을 남겨 주세요.</p>
        </div>
      </div>
    </dialog>
  );
}

function GuestbookReadReceipt() {
  const qc = useQueryClient();
  const [error, setError] = useState(false);
  useEffect(() => {
    api.readGuestbookNotifications()
      .then(() => qc.invalidateQueries({ queryKey: keys.guestbookNotifications }))
      .catch(() => setError(true));
  }, [qc]);
  return error ? <p role="alert" className="px-6 text-sm text-red-700">읽음 표시를 저장하지 못했어요. 방명록을 다시 열어 주세요.</p> : null;
}
