import { useMedia } from "../lib/media";
import { Icon } from "./ui";

export const PHOTO_TYPES = "image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif";

/** Take a photo or choose one (spec 054). On a touch screen the first opens the camera; elsewhere there's only the second,
 * because a computer ignores `capture` and both would do the same. */
export function PhotoPick({ onPick, label, multiple, busy, size, autoFocus, cameraOnly, primary, noCamera, zip, code }: {
  onPick: (files: FileList) => void;
  /** the words on the choosing button */
  label: string;
  multiple?: boolean; busy?: boolean; size?: "sm"; autoFocus?: boolean; primary?: boolean;
  /** only the camera button, and nothing at all without a touch screen */
  cameraOnly?: string;
  /** only the choosing button: for pictures that already exist */
  noCamera?: boolean;
  /** a zip of pictures will do too */
  zip?: boolean;
  /** a file with a drawing in code will do too */
  code?: boolean;
}) {
  const touch = useMedia("(pointer: coarse)");
  const cls = `btn file-btn${size === "sm" ? " btn-small" : ""}`;
  const picked = (e: React.ChangeEvent<HTMLInputElement>) => { if (e.target.files?.length) onPick(e.target.files); e.target.value = ""; };
  return (
    <>
      {touch && !noCamera && (
        <label className={primary ? `${cls} btn-primary` : cls}><Icon name="camera" size="sm" />{cameraOnly ?? "Take a photo"}
          <input type="file" className="sr-only" accept="image/*" capture="environment" disabled={busy} onChange={picked} />
        </label>
      )}
      {!cameraOnly && (
        <label className={cls} aria-busy={busy || undefined}>
          {busy ? <span className="spin" aria-hidden="true" /> : <Icon name="upload" size="sm" />}{label}
          <input type="file" className="sr-only" multiple={multiple} accept={[PHOTO_TYPES, zip && "application/zip,.zip", code && "image/svg+xml,text/html,text/plain,.svg,.html,.txt,.md"].filter(Boolean).join(",")} disabled={busy}
            data-autofocus={autoFocus && !touch ? "" : undefined} onChange={picked} />
        </label>
      )}
    </>
  );
}
