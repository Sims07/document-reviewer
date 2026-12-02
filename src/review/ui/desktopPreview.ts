import { renderDocxPreview } from "./docxPreview";

async function openPreview() {
  const input = document.getElementById("docx");
  if (!input) throw new Error("Missing document");
  const bytes = Uint8Array.from(atob(input.textContent ?? ""), (character) =>
    character.charCodeAt(0),
  );
  input.remove();
  const html = await renderDocxPreview(bytes);
  const frame = document.createElement("iframe");
  frame.title = "Aperçu du DAL";
  frame.setAttribute("sandbox", "");
  frame.referrerPolicy = "no-referrer";
  frame.addEventListener(
    "load",
    () => {
      document.title = "dr-ready";
    },
    { once: true },
  );
  frame.srcdoc = html;
  document.body.append(frame);
}

void openPreview().catch(() => {
  document.title = "dr-error";
});
