# Setting up web search

NEXUS searches the web through a search engine that you run yourself, called SearXNG. It costs nothing and needs no
account. It asks several public search engines for you and hands their results back. Without it everything else works,
and **Search the web** says "No search engine is set up".

The page `/search-setup` in the console holds the same steps, and tells you whether an engine answers.

## On a PC (Windows; macOS and Linux are the same)

1. Install Docker Desktop from docker.com, start it, and wait until it says that it is running.
2. Open PowerShell in the folder that holds NEXUS and run:

       docker compose -f deploy/search-engine.yml up -d

   The first time it downloads the engine, which takes about 270 MB of your disk.
3. In the console open `/search-setup` and press **Look again**. It says "A search engine answers at
   http://localhost:8888".

If you have the desktop bundle and no such folder, take the one file, `deploy/search-engine.yml`, from the project's
page, and run the command where you saved it: `docker compose -f search-engine.yml up -d`.

The engine starts again with Docker Desktop. To stop it, run the same command with `down` in place of `up -d`. It
answers your own computer alone, not your network.

## On a server

`docker compose --profile search up -d`, beside the profile you run already. No port is published; NEXUS reaches the
engine by its name.

## What leaves your computer, and when

- **No word of yours, until you confirm the words of a search.** You see the exact words first and can change them. One press
  of the button is one search, for the answer it was pressed for.
- To see whether an engine is there, the page and the search beside Ask ask it for its search page, with no words in the
  request, and only where its address says that it is on this computer or its network. An engine whose address does not say
  so is asked nothing before you confirm a search.
- Then those words go to your own engine, and from it to the public ones it asks. The release named in the file asks
  Brave, DuckDuckGo, Google and Wikidata as shipped. They see the words and your network's address, as they do when
  you search in a browser. What each keeps is in its own terms.
- The pages themselves are never fetched. NEXUS gives the model a line or two of each result, with the name of its site.
- NEXUS records each search before it leaves. The record of the answer shows that it was made and what came back; the
  words are in the request, where requests are kept.
- **A result is never stored as a fact.** Beside each one, **Keep a fact from this** lets you write one in your own words;
  it is kept as something you stated, with the page's address.

## When it does not work

| what the console says | what it means | what to do |
|---|---|---|
| No search engine is set up | nothing answers at the engine's address, or `SEARXNG_URL` holds one that cannot be read | is Docker Desktop running? Run the command above again. An address of your own begins with `http://` or `https://` |
| No answer came from the search engine's address | something took the request and gave no answer to it: the engine is starting, or another program uses that address | wait a moment and look again; if it stays so, change the address: see below |
| The search engine here answers with an error | an engine is there, and it is busy or failing | wait, or start it again |
| The search engine here does not give NEXUS its results | an engine is there, and its settings refuse the form NEXUS asks for | use the file above; or, in the engine's own `settings.yml`, add `json` to the list `formats` under `search` |
| What answers here is not a search engine NEXUS knows | another program uses that address | change the address: see below |
| ...none of the public ones it asks did | the engine works, and the public ones refused it or could not be reached | wait an hour: they limit how often one address may ask |

NEXUS asks at `http://localhost:8888`. For another address put `SEARXNG_URL=` and the address, with its `http://`, in the
`.env` file and start NEXUS again.

Until 1.5.0 the `search` profile never gave NEXUS a result: the engine's shipped settings refuse JSON, which is how
NEXUS asks. The compose file now tells it to allow that.

## Facts from Wikidata

**Bring in facts**, on the page where you ask, needs none of this: it asks wikidata.org itself. The word you type leaves
your computer when you press the button, and so does the number of the meaning you pick. Nothing is stored until you
tick it and press **Keep**. A fact from Wikidata fades within about five months unless you bring it in again, which starts it
afresh; once learning is switched on, use keeps it too. Traces shows when each was last brought in, where that was recorded.

ConceptNet is not offered in the console. Whether its public service still answers could not be established where this
was built; `POST /kb/seed/conceptnet` and the previous console still ask it.

## Checked, and not checked

The engine's file was run with Docker and answered NEXUS in JSON. The real Wikidata, ConceptNet and public search
engines could not be reached from where this was built. `python scripts/outside_check.py`, run on your own PC, asks the
three, each only after you type yes, and says whether NEXUS understood them. Until somebody has run it, nobody has
seen these features meet the real services.
