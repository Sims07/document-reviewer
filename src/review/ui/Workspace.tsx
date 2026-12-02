import { useRef, useState } from "react";
import type { CSSProperties, ChangeEvent, FormEvent } from "react";
import { renderAsync } from "docx-preview";
import { Button } from "../../shared/ui/design-system/Button";
import type { WorkspacePort } from "../ports/workspace";
import "./workspace.css";

const documentPolicy =
  "default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; font-src data: blob:; base-uri 'none'; form-action 'none'";

function SourcePanel({ title, port }: { title: string; port: WorkspacePort }) {
  const [url, setUrl] = useState("");
  const [frame, setFrame] = useState("");
  const [message, setMessage] = useState("Saisir une URL HTTPS.");
  const [error, setError] = useState(false);
  const id = title === "MegaOPEX" ? "mega" : "confluence";

  function validate(): string | undefined {
    try {
      const target = port.validateSource(url);
      setError(false);
      return target;
    } catch {
      setError(true);
      setMessage("URL HTTPS externe sans identifiants requise.");
      return undefined;
    }
  }

  function external(event: FormEvent) {
    event.preventDefault();
    const target = validate();
    if (!target) return;
    try {
      port.openExternal(target);
      setMessage(
        "Ouverture demandée. Si rien ne s’ouvre, vérifier les fenêtres autorisées dans Edge.",
      );
    } catch {
      setError(true);
      setMessage("Impossible de demander l’ouverture.");
    }
  }

  function embed() {
    const target = validate();
    if (!target) return;
    setFrame(target);
    setMessage(
      "Affichage demandé. Si le site refuse l’intégration ou le SSO, ouvrir dans le navigateur.",
    );
  }

  return (
    <section className="panel source" aria-label={title}>
      <div className="panel-header">
        <h2>{title}</h2>
        <form onSubmit={external}>
          <label htmlFor={id + "-url"}>URL de la source</label>
          <input
            id={id + "-url"}
            className="ds-input"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://…"
            required
            autoComplete="off"
            spellCheck={false}
          />
          <div className="actions">
            <Button className="primary" type="submit" disabled={!url}>
              Ouvrir dans le navigateur
            </Button>
            <Button onClick={embed} disabled={!url}>
              Essayer dans le panneau
            </Button>
            <Button
              disabled={!frame}
              onClick={() => {
                setFrame("");
                setError(false);
                setMessage("Vue fermée.");
              }}
            >
              Fermer
            </Button>
          </div>
        </form>
        <p role="status" className={error ? "ds-status error" : "ds-status"}>
          {message}
        </p>
      </div>
      {frame ? (
        <iframe
          className="remote-frame"
          title={"Vue " + title}
          src={frame}
          sandbox="allow-scripts allow-forms"
          referrerPolicy="no-referrer"
        />
      ) : (
        <div className="remote-slot">
          Utiliser le navigateur approuvé ou essayer l’affichage intégré.
        </div>
      )}
    </section>
  );
}

function DocumentPanel({ port }: { port: WorkspacePort }) {
  const input = useRef<HTMLInputElement>(null);
  const operation = useRef(0);
  const [name, setName] = useState("");
  const [preview, setPreview] = useState("");
  const [message, setMessage] = useState(
    "Sélectionner un DOCX local (20 Mio maximum).",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || busy) return;
    const id = ++operation.current;
    setBusy(true);
    setError(false);
    setMessage("Lecture locale du document…");
    try {
      const doc = await port.readDocument(file);
      const body = document.createElement("div");
      const styles = document.createElement("div");
      await renderAsync(doc.bytes, body, styles, {
        renderAltChunks: false,
        renderChanges: true,
        useBase64URL: true,
      });
      // The preview is never inserted into the privileged application DOM.
      for (const element of body.querySelectorAll(
        "a, script, iframe, object, embed, form, input, button, link, meta, base",
      )) {
        if (element.tagName.toLowerCase() === "a") {
          element.removeAttribute("href");
        } else {
          element.remove();
        }
      }
      if (operation.current !== id) return;
      setPreview(
        '<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' +
          documentPolicy +
          '"></head><body>' +
          styles.innerHTML +
          body.innerHTML +
          "</body></html>",
      );
      setName(doc.name);
      setMessage(
        "Aperçu local — vérifier la fidélité dans Word si nécessaire.",
      );
    } catch {
      if (operation.current !== id) return;
      setError(true);
      setMessage("Lecture impossible. Vérifier le format dans Word.");
    } finally {
      if (operation.current === id) setBusy(false);
    }
  }

  function clear() {
    ++operation.current;
    setBusy(false);
    setName("");
    setPreview("");
    setError(false);
    setMessage("Document retiré.");
  }

  return (
    <section className="panel document" aria-label="DAL Word">
      <div className="panel-header">
        <h2>DAL — Word</h2>
        <div className="actions">
          <input
            ref={input}
            type="file"
            accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            aria-label="Fichier DOCX"
            hidden
            onChange={(e) => void choose(e)}
          />
          <Button
            className="primary"
            disabled={busy}
            onClick={() => input.current?.click()}
          >
            Choisir un DOCX
          </Button>
          <Button disabled={!preview && !busy} onClick={clear}>
            {busy ? "Annuler" : "Retirer le document"}
          </Button>
        </div>
        <p className="filename">{name}</p>
        <p role="status" className={error ? "ds-status error" : "ds-status"}>
          {message}
        </p>
        <p className="ds-status">
          Pour ouvrir le fichier original dans Word, utiliser l’Explorateur
          Windows.
        </p>
      </div>
      {preview ? (
        <iframe
          className="document-content"
          title="Aperçu du DAL"
          sandbox=""
          referrerPolicy="no-referrer"
          srcDoc={preview}
        />
      ) : (
        <div className="remote-slot">Aucun document chargé.</div>
      )}
    </section>
  );
}

export function Workspace({ port }: { port: WorkspacePort }) {
  const [width, setWidth] = useState(50);
  return (
    <main>
      <header className="app-header">
        <div>
          <h1>Document Reviewer</h1>
          <p>Prototype PWA 0.2.0 · Lecture locale · Sans envoi de document</p>
        </div>
        <label className="size-control">
          Largeur du DAL{" "}
          <input
            type="range"
            min="32"
            max="68"
            value={width}
            onChange={(e) => setWidth(Number(e.target.value))}
          />{" "}
          {width}%
        </label>
      </header>
      <div
        className="workspace"
        style={{ "--document-width": width + "%" } as CSSProperties}
      >
        <DocumentPanel port={port} />
        <SourcePanel title="MegaOPEX" port={port} />
        <SourcePanel title="Confluence" port={port} />
      </div>
    </main>
  );
}
