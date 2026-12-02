import { renderAsync } from "docx-preview";

const documentPolicy =
  "default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; font-src data: blob:; base-uri 'none'; form-action 'none'";

export async function renderDocxPreview(bytes: Uint8Array): Promise<string> {
  const body = document.createElement("div");
  const styles = document.createElement("div");
  await renderAsync(bytes, body, styles, {
    renderAltChunks: false,
    renderChanges: true,
    useBase64URL: true,
  });
  // Only passive markup is transferred to the sandboxed preview.
  for (const element of body.querySelectorAll(
    "a, script, iframe, object, embed, form, input, button, link, meta, base",
  )) {
    if (element.tagName.toLowerCase() === "a") {
      element.removeAttribute("href");
      element.removeAttribute("xlink:href");
    } else {
      element.remove();
    }
  }
  return (
    '<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' +
    documentPolicy +
    '"></head><body>' +
    styles.innerHTML +
    body.innerHTML +
    "</body></html>"
  );
}
