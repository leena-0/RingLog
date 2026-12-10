"use client";

import { useLayoutEffect, useRef, useState } from "react";

/**
 * 칸에서 잘릴 수 있는 이름. 실제로 잘렸을 때만 전체 이름 말풍선(.goal-label-full)을 만든다.
 * 잘렸는지는 칸 크기가 바뀔 때마다 다시 잰다(ResizeObserver). 말풍선은 부모에 마우스를 올리면 보인다 (globals.css).
 * - axis "x": 한 줄에서 …로 잘리는 이름. 가로 넘침만 잰다
 *   (세로까지 재면 한글 글자 높이가 줄 높이보다 살짝 커서 안 잘린 것도 잘린 걸로 나온다)
 * - axis "y": 몇 줄까지만 보이고 …로 줄이는 이름. 세로 넘침만 잰다
 */
export function ClipText({ text, className, axis = "x" }: { text: string; className?: string; axis?: "x" | "y" }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [clipped, setClipped] = useState(false);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setClipped(axis === "y" ? el.scrollHeight > el.clientHeight + 2 : el.scrollWidth > el.clientWidth + 1);
    check();
    const observer = new ResizeObserver(check);
    observer.observe(el);
    return () => observer.disconnect();
  }, [text, axis]);
  return (
    <>
      <span ref={ref} className={className}>{text}</span>
      {clipped && <span className="goal-label-full" aria-hidden="true">{text}</span>}
    </>
  );
}
