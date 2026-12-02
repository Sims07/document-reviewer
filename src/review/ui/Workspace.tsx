import { useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { renderAsync } from "docx-preview";
import { Button } from "../../shared/ui/design-system/Button";
import type { SourceId } from "../domain/navigation";
import type { WorkspacePort } from "../ports/workspace";
import "./workspace.css";

const documentPolicy =
  "default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; font-src data: blob:; base-uri 'none'; form-action 'none'";

function SourcePanel({
  title,
  id,
  port,
  width,
}: {
  title: string;
  id: SourceId;
  port: WorkspacePort;
  width: number;
}) {
  const [url, setUrl] = useState("");
  const [message, setMessage] = useState("Saisir une URL HTTPS.");
  const [error, setError] = useState(false);

  function open(positioned: boolean) {
    let target: string;
    try {
      target = port.validateSource(url);
    } catch {
      setError(true);
      setMessage("URL HTTPS externe sans identifiants requise.");
      return;
    }
    try {
      port.openExternal(target, positioned ? { source: id, width } : undefined);
      setError(false);
      setMessage(
        "Ouverture demandée. Vérifier la fenêtre et sa position dans Edge.",
      );
    } catch {
      setError(true);
      setMessage("Impossible de demander l’ouverture. Réessayer.");
    }
  }

  function external(event: FormEvent) {
    event.preventDefault();
    open(true);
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
              {id === "mega"
                ? "Ouvrir en haut à droite"
                : "Ouvrir en bas à droite"}
            </Button>
            <Button onClick={() => open(false)} disabled={!url}>
              Ouvrir dans le navigateur
            </Button>
          </div>
        </form>
        <p role="status" className={error ? "ds-status error" : "ds-status"}>
          {message}
        </p>
      </div>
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
  const [placement, setPlacement] = useState("");
  return (
    <main>
      <header className="app-header">
        <div>
          <h1>Document Reviewer</h1>
          <p>Prototype PWA 0.3.0 · Lecture locale · Sans envoi de document</p>
        </div>
      </header>
      <details className="review-controls" open>
        <summary>Configurer les fenêtres de revue</summary>
        <div className="actions">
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
          <Button
            onClick={() => {
              try {
                port.positionDocument(width);
                setPlacement("Position demandée. Vérifier le résultat.");
              } catch {
                setPlacement("Position automatique indisponible.");
              }
            }}
          >
            Placer le DAL à gauche
          </Button>
        </div>
        <p role="status" className="ds-status">
          {placement}
        </p>
        <p className="ds-status">
          Ouvrir chaque source séparément. Si Edge ignore les dimensions,
          utiliser les dispositions Windows (Win + Z) ou déplacer les fenêtres
          manuellement. Fermer les sources dans Edge. Pour les repositionner,
          utiliser Windows plutôt que de rouvrir des fenêtres.
        </p>
        <div className="source-controls">
          <SourcePanel title="MegaOPEX" id="mega" port={port} width={width} />
          <SourcePanel
            title="Confluence"
            id="confluence"
            port={port}
            width={width}
          />
        </div>
      </details>
      <DocumentPanel port={port} />
    </main>
  );
}
