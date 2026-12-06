import type { CSSProperties } from "react";

/**
 * 글자마다 위쪽을 경첩 삼아 접혀 있다가 차례로 펼쳐지는 글자.
 * playKey가 0이면 가만히 있고, 바뀔 때마다 처음부터 다시 펼쳐진다 (마우스를 올릴 때마다 +1).
 */
export function FoldText({ text, playKey = 0, stagger = 45, className, style }: {
  text: string; playKey?: number; stagger?: number; className?: string; style?: CSSProperties;
}) {
  let index = 0;
  return (
    <span className={`fold-text ${className ?? ""}`} style={style}>
      <span className="sr-only">{text}</span>
      <span key={playKey} aria-hidden="true">
        {text.split(/(\s+)/).map((word, w) =>
          /^\s+$/.test(word) ? <span key={w}>{word}</span> : (
            <span key={w} className="fold-text-word">
              {Array.from(word).map((char, c) => (
                <span key={c} className={playKey ? "fold-text-char is-playing" : "fold-text-char"} style={{ animationDelay: `${index++ * stagger}ms` }}>{char}</span>
              ))}
            </span>
          ),
        )}
      </span>
    </span>
  );
}
