import { api } from "../api";
import { useApp } from "../app-context";
import { gaveBackDone, gotBackDone, isOverdue, loanLine, reminderText } from "../lib/loans";
import { undoCommit, useGate } from "../lib/undo";
import type { LoanBrief } from "../types";
import { Button, Icon } from "./ui";

interface ReturnResult { commit: string | null; to: string; phrase: string }

/** Got it back, Gave it back and Copy reminder (spec 034), the same on the answer card, the thing's page and Today.
 * Each write is one per tap and has Undo. */
export function useLoanActions() {
  const { changed, fail, toast } = useApp();
  const gate = useGate();

  function giveBack(loan: { id: string; direction: "out" | "in"; person_name: string }, name: string) {
    void gate.run(`return:${loan.id}`, async () => {
      try {
        const r = await api.post<ReturnResult>(`/api/loans/${encodeURIComponent(loan.id)}/return`, {});
        changed(loan.direction === "out" ? gotBackDone(name, r.phrase) : gaveBackDone(name, loan.person_name),
          { scopes: ["items", "places"], undo: undoCommit(r.commit, ["items", "places"]) });
      } catch (e) {
        fail(e, () => giveBack(loan, name));
      }
    });
  }

  /** The words go to the clipboard; when the browser won't allow it (an insecure page, a denied permission) the
   * message shows them, so they can be copied by hand. */
  async function copyReminder(person: string, name: string) {
    const text = reminderText(person, name);
    try {
      if (!navigator.clipboard?.writeText) throw new Error("no clipboard");
      await navigator.clipboard.writeText(text);
      toast(`Copied: “${text}”`);
    } catch {
      toast({ text: `Couldn't copy it. Here it is: “${text}”`, duration: null });
    }
  }

  return { giveBack, copyReminder, busy: (loanId: string) => gate.busy(`return:${loanId}`) };
}

/** "With Sam since 8 Sep (lent) · due Fri" with Got it back and Copy reminder; for a borrowed thing "Priya's ·
 * borrowed 3 Sep" with Gave it back. `quiet` steps the button down when the card already has a primary one. */
export function LoanBlock({ loan, item, quiet }: { loan: LoanBrief; item: { id: string; name: string }; quiet?: boolean }) {
  const { giveBack, copyReminder, busy } = useLoanActions();
  const late = isOverdue(loan);
  const out = loan.direction === "out";
  return (
    <div className={late ? "loan-block late" : "loan-block"}>
      <p className="loan-text">
        <Icon name="person" size="sm" />
        <span>{loanLine(loan)}</span>
      </p>
      <div className="row loan-actions">
        <Button size="sm" variant={quiet ? "secondary" : "primary"} busy={busy(loan.id)} onClick={() => giveBack(loan, item.name)}
          title={out ? `${loan.person_name} gave ${item.name} back: log it where it goes now` : `You gave ${item.name} back to ${loan.person_name}`}>
          {out ? "Got it back" : "Gave it back"}</Button>
        {out && (
          <Button size="sm" variant="quiet" icon="copy" onClick={() => void copyReminder(loan.person_name, item.name)}
            title={`Copy “${reminderText(loan.person_name, item.name)}” to send to ${loan.person_name}`}>Copy reminder</Button>
        )}
      </div>
    </div>
  );
}
