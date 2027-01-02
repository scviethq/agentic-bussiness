import { useCallback, useEffect, useState } from "react";
import { ApiError, UNAUTHORIZED_EVENT, api, type SignedIn } from "./api";
import { Art } from "./Art";
import { Accounts } from "./pages/Accounts";
import { BusinessDetail } from "./pages/BusinessDetail";
import { BusinessList } from "./pages/BusinessList";
import { CreateBusiness } from "./pages/CreateBusiness";
import { DraftPages } from "./pages/draft/DraftPages";
import { STEPS, type Step } from "./pages/draft/steps";
import { Login } from "./pages/Login";
import { SetPassword } from "./pages/SetPassword";
import { Watch, useProblemCount } from "./pages/Watch";

type Route = { page: "list" | "new" | "accounts" | "watch" } | { page: "detail"; slug: string } | { page: "draft"; slug: string; step: Step } | { page: "password"; token: string };

function parse(hash: string): Route {
  const detail = hash.match(/^#\/b\/([a-z0-9-]+)$/);
  if (detail) return { page: "detail", slug: detail[1] };
  const draft = hash.match(/^#\/b\/([a-z0-9-]+)\/([a-z-]+)$/);
  const step = STEPS.find(([key]) => key === draft?.[2])?.[0];
  if (draft && step) return { page: "draft", slug: draft[1], step };
  const password = hash.match(/^#\/dat-mat-khau\/([\w-]+)$/);
  if (password) return { page: "password", token: password[1] };
  if (hash === "#/new") return { page: "new" };
  if (hash === "#/tai-khoan") return { page: "accounts" };
  if (hash === "#/van-hanh") return { page: "watch" };
  return { page: "list" };
}

export function App() {
  const [me, setMe] = useState<SignedIn | null | undefined>(undefined); // undefined: chưa hỏi máy chủ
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

  const problems = useProblemCount(!!me && !me.next);

  const ask = useCallback(() => {
    setError(null);
    api.me().then(setMe).catch((e: Error) => {
      if (e instanceof ApiError && e.status === 401) setMe(null);
      else setError(e.message);
    });
  }, []);
  const settingPassword = route.page === "password";
  useEffect(() => { if (!settingPassword && me === undefined) ask(); }, [settingPassword, me, ask]);

  const go = (hash: string) => {
    window.location.hash = hash;
    setRoute(parse(hash));
  };
  const enter = (user: SignedIn) => { setExpired(false); setMe(user); };

  async function logout() {
    setError(null);
    try {
      await api.logout();
      setMe(null);
      setExpired(false);
      go("#/");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (route.page === "password") {
    return (
      <SetPassword key={route.token} token={route.token} onDone={(user) => {
        window.history.replaceState(null, "", "#/"); // bỏ token khỏi lịch sử trình duyệt
        setRoute({ page: "list" });
        enter(user);
      }} />
    );
  }
  if (me === null || me?.next) return <Login me={me} expired={expired} onDone={enter} onRestart={() => setMe(null)} />;
  if (me === undefined) {
    return (
      <main className="narrow stack">
        {error ? <><p className="error" role="alert">{error}</p><div><button onClick={ask}>Thử lại</button></div></>
          : <p className="muted">Đang tải…</p>}
      </main>
    );
  }

  const list = <BusinessList me={me} onOpen={(slug) => go(`#/b/${slug}`)} onNew={() => go("#/new")} />;
  const page = () => {
    switch (route.page) {
      case "new": return <CreateBusiness onCreated={(slug) => go(`#/b/${slug}`)} onCancel={() => go("#/")} />;
      case "detail": return <BusinessDetail key={route.slug} slug={route.slug} me={me} onBack={() => go("#/")} />;
      case "draft": return <DraftPages key={route.slug} slug={route.slug} step={route.step} />;
      case "watch": return <Watch />;
      case "accounts": return me.is_admin ? <Accounts me={me} /> : list;
      default: return list;
    }
  };

  const here = (on: boolean) => (on ? "page" as const : undefined);
  return (
    <div className="app">
      <nav className="rail" aria-label="Studio">
        <a className="brand" href="#/"><Art scene="robot" />Studio</a>
        {/* Ở trang khai thì chỗ này nhường cho các bước khai, xem DraftPages. */}
        {route.page !== "draft" && <>
          <a className="go" href="#/" aria-current={here(route.page !== "accounts" && route.page !== "watch")}><Art scene="to-chuc" />Doanh nghiệp</a>
          <a className="go" href="#/van-hanh" aria-current={here(route.page === "watch")}><Art scene="van-hanh" />Vận hành{problems > 0 && <span className="count" aria-label={`, ${problems} việc cần xử lý`}>{problems}</span>}</a>
          {me.is_admin && <a className="go" href="#/tai-khoan" aria-current={here(route.page === "accounts")}><Art scene="vai-tro" />Tài khoản</a>}
        </>}
        <div className="who"><span className="muted">{me.name || me.email}</span>
          <button className="link" onClick={logout}>Đăng xuất</button></div>
      </nav>
      <div className="page">
        {error && <p className="error" role="alert">{error}</p>}
        {page()}
      </div>
    </div>
  );
}
