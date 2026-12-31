import { useState } from "react";
import { errorText } from "../api";
import { readScan } from "../lib/product";
import { PhotoPick } from "./PhotoPick";

/** Chrome on Android and on a Mac can read a barcode in a picture by itself. Elsewhere the number is typed. */
type Detector = new () => { detect(image: ImageBitmap): Promise<{ rawValue: string }[]> };
const detector = () => (globalThis as { BarcodeDetector?: Detector }).BarcodeDetector;

export function ScanCode({ onRead }: { onRead: (found: { url: string } | { code: string }) => void }) {
  const [problem, setProblem] = useState(""), [busy, setBusy] = useState(false);
  const Reader = detector();
  if (!Reader) return null;
  async function read(files: FileList) {
    setBusy(true); setProblem("");
    try {
      const codes = await new Reader!().detect(await createImageBitmap(files[0]));
      const found = codes.map((c) => readScan(c.rawValue)).find(Boolean);
      if (found) onRead(found); else setProblem("There's no barcode to read in that picture. Go closer, or type the number under it.");
    } catch (e) { setProblem(errorText(e)); } finally { setBusy(false); }
  }
  return (
    <>
      <span className="row"><PhotoPick size="sm" busy={busy} label="Read the barcode in a photo" onPick={(f) => void read(f)} /></span>
      {problem && <p className="error small" role="alert">{problem}</p>}
    </>
  );
}

export interface ProductDraft { brand: string; model: string; code: string; link: string }
export const NO_PRODUCT: ProductDraft = { brand: "", model: "", code: "", link: "" };

/** Which product it is, while adding it (spec 067). `of` says which one, when there are several on the page. */
export function ProductFields({ value, onChange, of, make = true }: { value: ProductDraft; onChange: (next: ProductDraft) => void; of?: string; make?: boolean }) {
  const set = (part: Partial<ProductDraft>) => onChange({ ...value, ...part });
  const field = (key: keyof ProductDraft, label: string, max: number, more?: React.InputHTMLAttributes<HTMLInputElement>) => (
    <label className="field"><span>{label}{of && <span className="sr-only"> of {of}</span>}</span>
      <input className="input" value={value[key]} maxLength={max} onChange={(e) => set({ [key]: e.target.value })} {...more} /></label>);
  return (
    <div className="product-fields">
      {make && <div className="field-row">{field("brand", "Brand", 80)}{field("model", "Model", 80)}</div>}
      <div className="field-row">
        {field("link", "Shop link", 2000, { placeholder: "https://…", type: "url", inputMode: "url", autoCapitalize: "none", spellCheck: false })}
        {field("code", "Product code", 40, { placeholder: "On the label or barcode", spellCheck: false })}
      </div>
      <ScanCode onRead={(f) => set("url" in f ? { link: f.url } : { code: f.code })} />
    </div>
  );
}
