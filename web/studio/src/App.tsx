import { useEffect, useState } from "react";
import { UNAUTHORIZED_EVENT, getToken } from "./api";
import { BusinessDetail } from "./pages/BusinessDetail";
import { BusinessList } from "./pages/BusinessList";
import { CreateBusiness } from "./pages/CreateBusiness";
import { TokenGate } from "./pages/TokenGate";

type Route = { page: "list" } | { page: "new" } | { page: "detail"; slug: string };

function parse(hash: string): Route {
  const m = hash.match(/^#\/b\/([a-z0-9-]+)$/);
  if (m) return { page: "detail", slug: m[1] };
  if (hash === "#/new") return { page: "new" };
  return { page: "list" };
}

export function App() {
  const [authed, setAuthed] = useState(() => !!getToken());
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));

  useEffect(() => {
    const onHash = () => setRoute(parse(window.location.hash));
    const onUnauthorized = () => setAuthed(false);
    window.addEventListener("hashchange", onHash);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    };
  }, []);

  const go = (hash: string) => {
    window.location.hash = hash;
    setRoute(parse(hash));
  };

  if (!authed) return <TokenGate onDone={() => setAuthed(true)} />;
  if (route.page === "new") return <CreateBusiness onCreated={(slug) => go(`#/b/${slug}`)} onCancel={() => go("#/")} />;
  if (route.page === "detail") return <BusinessDetail key={route.slug} slug={route.slug} onBack={() => go("#/")} />;
  return <BusinessList onOpen={(slug) => go(`#/b/${slug}`)} onNew={() => go("#/new")} />;
}
