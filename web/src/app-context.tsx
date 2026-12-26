import { createContext, useContext } from "react";
import type { Scope } from "./lib/refresh";
import type { ToastInput, ToastKind } from "./lib/toastQueue";
import type { Near } from "./lib/suggest";
import type { Category, Place } from "./types";

/** What to put in the Add dialog before it opens (spec 029). */
export interface AddItemInit {
  name?: string;
  /** "Where is it now?" */
  location?: string;
  /** a photo just taken of it (spec 054) */
  photo?: File;
}

export interface LogOptions {
  /** places this screen suggests first (a piece of furniture's own spots) */
  places?: Near[];
  /** words for the "Or type it" line, e.g. what Find didn't know (spec 030) */
  text?: string;
}

/** How to take a write back: run it, then say so. */
export interface UndoSpec {
  run: () => Promise<unknown>;
  /** the message after it worked, e.g. "Took back the use of Watch", or made from what `run` answered
   * (an undo commit says what it did: "Undone: House keys → Key bowl of the entry table, Hall") */
  done?: string | ((result: unknown) => string);
  scopes?: Scope[];
}

export interface ChangeOptions {
  /** what the write touched; omitted means "refresh everything" */
  scopes?: Scope[];
  undo?: UndoSpec;
}

export interface Ctx {
  /** After a successful write: refresh what it touched and say what happened, with Undo when there is one. */
  changed: (message?: string, opts?: ChangeOptions) => void;
  toast: (input: string | ToastInput, kind?: ToastKind) => void;
  /** An error toast for a failed write; `retry` adds Try again (and keeps it until it's closed). */
  fail: (error: unknown, retry?: () => unknown) => void;
  places: Place[];
  categories: Category[];
  /** Settings › Show git details: commit hashes and blobs on everyday screens (read by 028 and 030). */
  gitDetails: boolean;
  openLog: (itemId?: string, itemName?: string, mode?: "seen" | "moved", opts?: LogOptions) => void;
  openCheck: (itemId: string, itemName: string, candidates: { location: string; phrase: string }[]) => void;
  openAddItem: (init?: AddItemInit) => void;
  /** Add many (spec 035): a typed list or a CSV file. `file` opens the file chooser straight away. */
  openAddMany: (init?: { file?: boolean }) => void;
  /** Settings › Back up… (spec 035): the export and restore commands */
  openBackup: () => void;
  navigate: (hash: string) => void;
}

export const AppCtx = createContext<Ctx | null>(null);

export function useApp(): Ctx {
  const ctx = useContext(AppCtx);
  if (!ctx) throw new Error("useApp outside <AppCtx.Provider>");
  return ctx;
}
