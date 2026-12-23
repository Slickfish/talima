// How the console writes a time, an id and a count, and the words it has for a door and a review.

const EXACT = new Intl.DateTimeFormat(undefined, {
  year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", timeZoneName: "short",
});
const BRIEF = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

/** A time where this browser is, with the zone it is written in; `utc` is what the record holds. */
export const when = (ts: number): string => EXACT.format(new Date(ts * 1000));
/** The same, short, where the exact time is one click away. */
export const brief = (ts: number): string => BRIEF.format(new Date(ts * 1000));
export const utc = (ts: number): string => `${new Date(ts * 1000).toISOString()} (UTC)`;

export const short = (id: string): string => id.slice(0, 8);

export const many = (n: number, one: string, more = `${one}s`): string => `${n.toLocaleString("en")} ${n === 1 ? one : more}`;

export const DOORS: Record<string, string> = {
  full_turn: "Console",
  mcp_block: "MCP client",
  intercepted: "Intercepted exchange",
};

export const REVIEWED: Record<string, string> = { right: "right", wrong: "wrong", not_sure: "not sure" };

/** What a record, a claim or a turn is at while nobody has said (`backend/classification.py`). */
export const UNDECLARED = "not declared";

/** An instant a person typed in their own time, as the instance asks for it: with its offset. */
export function instant(local: string): string {
  const at = new Date(local);
  return Number.isNaN(at.getTime()) ? "" : at.toISOString();
}
