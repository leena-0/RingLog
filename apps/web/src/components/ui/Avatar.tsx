const COLORS = ["#FFB5CB", "var(--color-leaf-line)", "#CDBFFF", "#FFD2B3", "#BFE6FF"];

export function Avatar({ name, id, size = 36, color }: { name: string; id: number; size?: number; color?: string }) {
  return (
    <span
      aria-hidden="true"
      className="inline-grid place-items-center rounded-full border-2 border-paper font-[family-name:var(--font-display)] text-ink shrink-0"
      style={{ width: size, height: size, background: color ?? COLORS[id % COLORS.length], fontSize: size * 0.34 }}
    >
      {name.length > 2 ? name.slice(1, 3) : name}
    </span>
  );
}
