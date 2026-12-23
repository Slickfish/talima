// Every read and act of the console goes through here, so a failure is told in one sentence, the same wherever it
// happens. The session's cookie signs each request; the page holds no token.

export type Body = Record<string, unknown>;
export type Failed = { ok: false; status: number; say: string; body: Body };
export type Got<T> = { ok: true; data: T } | Failed;

const UNREACHABLE = "The instance did not answer. Check that it is running, then try again.";
const SAY: Record<number, string> = {
  401: "This page is not signed in to the instance. Reload the page to sign in.",
  403: "The instance refused this request.",
  404: "The instance holds nothing at this address.",
};

/** What a refusal's body says, in words: its own sentence where it has one, and the name of what was refused. */
function said(body: Body): string {
  if (Array.isArray(body.detail)) {
    return body.detail.map((d) => String((d as Body).msg ?? "")).filter(Boolean).join("; ");
  }
  const why = [body.detail, body.hint].find((words) => typeof words === "string" && words) as string | undefined;
  if (typeof body.error !== "string") return why ?? "";
  const takes = Array.isArray(body.valid) ? ` It takes: ${body.valid.join(", ")}.`
    : typeof body.max_chars === "number" ? ` It takes at most ${body.max_chars} characters.` : "";
  return `The instance did not accept this: ${body.error.replace(/_/g, " ")}.${takes}${why ? ` ${why}` : ""}`;
}

export function failed(status: number, body: Body = {}): Failed {
  if (status === 0) return { ok: false, status, say: UNREACHABLE, body };
  if (status >= 500 && !said(body)) {
    return { ok: false, status, say: `The instance failed while it answered (HTTP ${status}). Its log says why.`, body };
  }
  const own = status === 401 ? "" : said(body);
  return { ok: false, status, say: SAY[status] && !own ? SAY[status] : own || `The instance answered HTTP ${status}.`, body };
}

async function call<T>(path: string, init: RequestInit): Promise<Got<T>> {
  let response: Response;
  try {
    response = await fetch(path, { credentials: "same-origin", ...init });
  } catch {
    return failed(0);
  }
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    body = {};
  }
  return response.ok ? { ok: true, data: body as T } : failed(response.status, (body ?? {}) as Body);
}

export type Asked = Record<string, string | number | undefined>;

export function read<T>(path: string, asked: Asked = {}): Promise<Got<T>> {
  const given = Object.entries(asked).filter(([, value]) => value !== undefined && value !== "");
  const query = new URLSearchParams(given.map(([name, value]) => [name, String(value)])).toString();
  return call<T>(query ? `${path}?${query}` : path, {});
}

export function act<T>(path: string, body: Body): Promise<Got<T>> {
  return call<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

/** The levels a view was refused for holding (UI-0): empty when that is not why it failed. */
export function levelsOf(failure: Failed): string[] {
  const levels = failure.body.levels;
  return failure.body.refused === "mixed_classification" && Array.isArray(levels) ? levels.map(String) : [];
}

/** Gives a person a file, exactly the bytes named. */
export function save(name: string, content: BlobPart, type = "application/json"): void {
  const address = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = address;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(address), 60_000);
}
