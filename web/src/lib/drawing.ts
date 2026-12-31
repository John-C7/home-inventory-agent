/** A drawing by Claude, as a picture (spec 066). The server has already taken out everything but shapes, and an <img> runs no
 * scripts and loads nothing from outside, whatever the code says. */
export async function rasterise(svg: string, limit = 20_000): Promise<Blob> {
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try {
    const img = new Image();
    let timer = 0;
    await Promise.race([
      new Promise<void>((done, fail) => { img.onload = () => done(); img.onerror = () => fail(new Error("Your browser couldn't draw this one.")); img.src = url; }),
      new Promise<never>((_, fail) => { timer = window.setTimeout(() => fail(new Error("This drawing takes too long to open.")), limit); }),
    ]).finally(() => clearTimeout(timer));
    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    canvas.getContext("2d")!.drawImage(img, 0, 0);
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"));
    if (!blob) throw new Error("Your browser couldn't draw this one.");
    return blob;
  } finally { URL.revokeObjectURL(url); }
}

/** A file that holds code and not a picture: what Claude gives you to download. */
export const isCode = (f: { name: string; type: string }) => /\.(svg|html?|txt|md|xml)$/i.test(f.name) || /^(image\/svg\+xml|text\/)/.test(f.type);
