import { useCallback, useEffect, useState } from "react";
import { ApiError, UNAUTHORIZED_EVENT, api, type Me, type Menu } from "./api";
import { Connections } from "./pages/Connections";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";
import { People } from "./pages/People";
import { SetPassword } from "./pages/SetPassword";
import { ViewPage } from "./pages/ViewPage";

type Route = { page: "home" | "people" | "connections" } | { page: "view"; id: string } | { page: "password"; token: string };

function parse(hash: string): Route {
  const view = hash.match(/^#\/v\/(\w+)$/);
  if (view) return { page: "view", id: view[1] };
  const password = hash.match(/^#\/dat-mat-khau\/([\w-]+)$/);
  if (password) return { page: "password", token: password[1] };
  if (hash === "#/nguoi-dung") return { page: "people" };
  if (hash === "#/ket-noi") return { page: "connections" };
  return { page: "home" };
}

export function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined); // undefined: chưa hỏi máy chủ
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));

  useEffect(() => {
    const onHash = () => setRoute(parse(window.location.hash));
    const onUnauthorized = () => { setMe(null); setExpired(true); };
    window.addEventListener("hashchange", onHash);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    };
  }, []);

  const ask = useCallback(() => {
    setError(null);
    api.me().then(setMe).catch((e: Error) => {
      if (e instanceof ApiError && e.status === 401) setMe(null);
      else setError(e.message);
    });
  }, []);
  const settingPassword = route.page === "password";
  useEffect(() => { if (!settingPassword && me === undefined) ask(); }, [settingPassword, me, ask]);

  const enter = (user: Me) => { setExpired(false); setMe(user); };

  if (route.page === "password") {
    return (
      <SetPassword key={route.token} token={route.token} onDone={(user) => {
        window.history.replaceState(null, "", "#/"); // bỏ mã khỏi lịch sử trình duyệt
        setRoute({ page: "home" });
        enter(user);
      }} />
    );
  }
  if (me === undefined) {
    return (
      <main className="narrow stack">
        {error ? <><p className="error" role="alert">{error}</p><div><button onClick={ask}>Thử lại</button></div></> : <p className="muted">Đang tải…</p>}
      </main>
    );
  }
  if (me === null || me.next) return <Login me={me} expired={expired} onDone={enter} onRestart={() => setMe(null)} />;
  return <Desk key={me.email} me={me} route={route} onOut={() => { setMe(null); setExpired(false); window.location.hash = "#/"; }} />;
}

function Desk({ me, route, onOut }: { me: Me; route: Route; onOut: () => void }) {
  const [menu, setMenu] = useState<Menu | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false); // menu trên điện thoại

  const load = useCallback(() => {
    setError(null);
    api.menu().then(setMenu).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load]);
  useEffect(() => { setOpen(false); window.scrollTo?.(0, 0); }, [route]);

  async function logout() {
    try {
      await api.logout();
      onOut();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const here = (hash: string) => (window.location.hash || "#/") === hash ? "page" as const : undefined;
  const groups = [...new Set(menu?.menu.map((m) => m.group ?? "") ?? [])];

  function page() {
    if (route.page === "people") return me.is_admin ? <People me={me} onChanged={load} /> : <p className="muted">Bạn không có trang này.</p>;
    if (route.page === "connections") return me.is_admin ? <Connections /> : <p className="muted">Bạn không có trang này.</p>;
    if (!menu) return error ? <button onClick={load}>Thử lại</button> : <p className="muted">Đang tải…</p>;
    if (route.page === "view") {
      const view = menu.views[route.id];
      return view ? <ViewPage key={route.id} id={route.id} view={view} units={menu.org_units} /> : <p className="muted">Bạn không có màn hình này.</p>;
    }
    return <Home me={me} menu={menu} />;
  }

  return (
    <div className={open ? "desk open" : "desk"}>
      <header className="bar">
        <button className="menu-button" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)}>Menu</button>
        <a className="brand" href="#/">{me.business}</a>
        <span className="grow" />
        <span className="muted who">{me.name}</span>
        <button className="link" onClick={logout}>Đăng xuất</button>
      </header>
      <nav id="menu" className="side" aria-label="Menu">
        <a href="#/" aria-current={here("#/")}>Trang chủ</a>
        {groups.map((g) => (
          <div key={g} className="group">
            {g && <span className="group-name">{g}</span>}
            {menu!.menu.filter((m) => (m.group ?? "") === g).map((m) => (
              <a key={m.view_id} href={`#/v/${m.view_id}`} aria-current={here(`#/v/${m.view_id}`)}>{menu!.views[m.view_id].label}</a>
            ))}
          </div>
        ))}
        {me.is_admin && (
          <div className="group">
            <span className="group-name">Quản trị</span>
            <a href="#/nguoi-dung" aria-current={here("#/nguoi-dung")}>Người dùng</a>
            <a href="#/ket-noi" aria-current={here("#/ket-noi")}>Kết nối</a>
          </div>
        )}
      </nav>
      <main>
        {menu?.sample && <p className="sample" role="note"><b>Tài khoản thử.</b> Mọi số liệu ở đây là số mẫu, không phải của doanh nghiệp.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        {page()}
      </main>
    </div>
  );
}
