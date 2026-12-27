// How to set up a search engine on a PC (CM-6), and whether one answers. The same steps are in docs/SEARCH_SETUP.md, which says more.
import { NOT_LOOKED, NO_ENGINE, isSetUp, useEngine } from "./search";
import { Shown } from "./text";

const COMMAND = "docker compose -f deploy/search-engine.yml up -d";

export function SearchSetup() {
  const { engine, say, look } = useEngine();
  const ready = engine?.state === "ready", elsewhere = isSetUp(engine) && !ready;
  return (
    <main id="page">
      <h1>Set up web search</h1>
      <p aria-live="polite" class={ready ? "said good" : "meta"} data-engine={engine?.state ?? ""}>
        {say ? <Shown text={say} /> : !engine ? "Looking for the search engine…"
          : <>{ready ? "A search engine answers" : elsewhere ? "A search engine is set up" : NO_ENGINE[engine.state] ?? NO_ENGINE.failed}{engine.address && <> at <Shown text={engine.address} /></>}</>}
      </p>
      <p>
        <button type="button" onClick={look}>Look again</button>{" "}
        <span class="meta">{elsewhere ? NOT_LOOKED : "This asks the engine for its search page. No words are sent."}</span>
      </p>
      <section class="panel" aria-labelledby="steps">
        <h2 id="steps">On your own PC</h2>
        <p>NEXUS asks a search engine that runs beside it on your computer, called SearXNG. It costs nothing and needs no account.</p>
        <ol class="steps">
          <li>Install Docker Desktop from docker.com, start it, and wait until it says that it is running.</li>
          <li>Open PowerShell in the folder that holds NEXUS, and run <code>{COMMAND}</code></li>
          <li>The first time it downloads the engine, which takes about 270 MB of your disk. Then press “Look again” above.</li>
        </ol>
        <p class="meta">
          If you have NEXUS as a desktop bundle and no such folder, take the one file, deploy/search-engine.yml, from the project's page and
          run the command where you saved it, with its name. To stop the engine, run the same command with “down” in place of “up -d”.
        </p>
      </section>
      <section class="panel" aria-labelledby="leaves">
        <h2 id="leaves">What leaves your computer</h2>
        <p>
          No words of yours, until you confirm those of a search. Then those words go to your own engine, which asks public search engines for
          them. They see the words and your network's address. The pages themselves are never fetched. To see whether an engine is there, this
          page and the search beside Ask ask it for its search page, where its address says that it is on this computer or its network.
        </p>
      </section>
      <section class="panel" aria-labelledby="refuses">
        <h2 id="refuses">If it answers and still does not work</h2>
        <p>
          An engine set up another way refuses NEXUS until its settings allow JSON: in its settings.yml, under “search”, the list called
          “formats” needs the word json in it. If it runs at another address, put the whole of that address, from its http on, in the
          .env file as <code>SEARXNG_URL</code> and start NEXUS again.
        </p>
      </section>
    </main>
  );
}
