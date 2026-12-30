import type { Me, Menu } from "../api";
import { Block } from "../blocks/Block";

export function Home({ me, menu }: { me: Me; menu: Menu }) {
  const cards = menu.home.flatMap((card) => {
    const view = menu.views[card.view_id];
    const spec = view?.blocks.find((b) => b.key === card.block);
    return spec ? [{ ...card, view, spec }] : [];
  });
  if (!menu.menu.length && !cards.length) {
    return (
      <>
        <h1>Chào {me.name}</h1>
        <p className="muted">{me.is_admin ? "Bạn chưa giữ vai trò nào nên chưa có màn hình làm việc. Mở trang Người dùng để giao vai trò cho mọi người, kể cả cho bạn."
          : "Bạn chưa được giao vai trò nào nên chưa có màn hình làm việc. Hãy nhắn quản trị của doanh nghiệp."}</p>
      </>
    );
  }
  return (
    <>
      <header className="page"><h1>Chào {me.name}</h1><span className="muted">{menu.roles.join(", ")}</span></header>
      {cards.length ? (
        <div className="blocks">
          {cards.map((c) => (
            <Block key={`${c.view_id}.${c.block}`} view={c.view_id} spec={{ ...c.spec, size: c.size, title: c.spec.title ?? c.view.label }}
              filters={Object.fromEntries(c.view.filters.map((f) => [f.key, f.value]))} href={`#/v/${c.view_id}`} />
          ))}
        </div>
      ) : (
        <ul className="plain links">{menu.menu.map((m) => <li key={m.view_id}><a href={`#/v/${m.view_id}`}>{menu.views[m.view_id].label}</a></li>)}</ul>
      )}
    </>
  );
}
