// The console's shell: the pages of the enterprise console and the way between them. Each page is its own address,
// served by the instance; a link is an ordinary navigation, so every page load is given its own nonce and policy by the
// server. A page with nothing on it yet is reachable and is not linked.
import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { read } from "./api";
import { Ask } from "./ask";
import { SearchSetup } from "./setup";
import { Given } from "./text";
import { Trace } from "./trace";

type Who = { auth_mode: string; login: string | null };
type Page = { path: string; name: string; linked: boolean; show: (who: Who | null) => ComponentChildren };

export const PAGES: Page[] = [
  { path: "/", name: "Ask", linked: true, show: (who) => <Ask proxy={who?.auth_mode === "proxy"} /> },
  { path: "/trace", name: "Traces", linked: true, show: () => <Trace /> },
  { path: "/search-setup", name: "Set up web search", linked: false, show: () => <SearchSetup /> },
  {
    path: "/recalls", name: "Recalls and cases", linked: false,
    show: () => (
      <main id="page">
        <h1>Recalls and cases</h1>
        <p class="empty">Nothing is shown here yet. Recalls, cases and review are built in a later part of the console.</p>
      </main>
    ),
  },
];

export function pageFor(path: string): Page {
  return PAGES.find((page) => page.path === path) ?? PAGES[0];
}

export function App({ path }: { path: string }) {
  const page = pageFor(path);
  const [who, setWho] = useState<Who | null>(null);
  document.title = `${page.name} · NEXUS console`;
  useEffect(() => {
    void read<Who>("/whoami").then((got) => { if (got.ok) setWho(got.data); });
  }, []);
  return (
    <div class="shell">
      <nav aria-label="Main">
        <div class="brand">NEXUS</div>
        {PAGES.filter((p) => p.linked).map((p) => (
          <a href={p.path} aria-current={p.path === page.path ? "page" : undefined}>{p.name}</a>
        ))}
        <div class="foot">
          {who?.login && <span class="who">Signed in as <Given text={who.login} /></span>}
          <a class="legacy" href="/legacy">The previous console</a>
        </div>
      </nav>
      {page.show(who)}
    </div>
  );
}
