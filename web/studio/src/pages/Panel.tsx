import { useId, type ReactNode } from "react";

/** Hộp hỏi lại nằm ngay trong trang. Esc để đóng. */
export function Panel({ title, children, onCancel }: { title: string; children: ReactNode; onCancel: () => void }) {
  const id = useId();
  return (
    <section role="dialog" aria-labelledby={id} className="panel stack" onKeyDown={(e) => e.key === "Escape" && onCancel()}>
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  );
}
