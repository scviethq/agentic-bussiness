import { useCallback, useEffect, useState } from "react";
import { ApiError, UNAUTHORIZED_EVENT, api, type SignedIn } from "./api";
import { Accounts } from "./pages/Accounts";
import { BusinessDetail } from "./pages/BusinessDetail";
import { BusinessList } from "./pages/BusinessList";
import { CreateBusiness } from "./pages/CreateBusiness";
import { DraftPages } from "./pages/draft/DraftPages";
import { STEPS, type Step } from "./pages/draft/steps";
import { Login } from "./pages/Login";
import { SetPassword } from "./pages/SetPassword";

type Route = { page: "list" | "new" | "accounts" } | { page: "detail"; slug: string } | { page: "draft"; slug: string; step: Step } | { page: "password"; token: string };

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
      case "accounts": return me.is_admin ? <Accounts me={me} /> : list;
      default: return list;
    }
  };

  return (
    <>
      <nav className="row top" aria-label="Studio">
        <a className="brand" href="#/">Studio</a>
        <span className="grow" />
        {me.is_admin && <a href="#/tai-khoan">Tài khoản</a>}
        <span className="muted">{me.name || me.email}</span>
        <button className="link" onClick={logout}>Đăng xuất</button>
      </nav>
      {error && <p className="error" role="alert">{error}</p>}
      {page()}
    </>
  );
}
