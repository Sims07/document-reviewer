import { useEffect, useRef, useState } from "react";
import type { CSSProperties, FormEvent } from "react";
import { renderAsync } from "docx-preview";
import { Button } from "../../shared/ui/design-system/Button";
import type { SourceId } from "../domain/navigation";
import type { WorkspacePort } from "../ports/workspace";
import "./workspace.css";

function SourcePanel({
  source,
  title,
  port,
}: {
  source: SourceId;
  title: string;
  port: WorkspacePort;
}) {
  const [url, setUrl] = useState("");
  const [origins, setOrigins] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("Saisir une URL HTTPS.");
  const [error, setError] = useState(false);
  const slot = useRef<HTMLDivElement>(null);
  const operation = useRef(0);

  useEffect(() => {
    const node = slot.current;
    if (!node) return;
    const sync = () => {
      const { x, y, width, height } = node.getBoundingClientRect();
      void port.layout(source, { x, y, width, height }).catch(() => {
        setError(true);
        setMessage("Positionnement indisponible.");
      });
    };
    const observer = new ResizeObserver(sync);
    observer.observe(node);
    window.addEventListener("resize", sync);
    sync();
    const remove = port.onStatus((status) => {
      if (status.source === source) {
        setMessage(status.message);
        setError(true);
      }
    });
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", sync);
      remove();
    };
  }, [source, port]);

  async function load(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const id = ++operation.current;
    setBusy(true);
    setError(false);
    setMessage("Connexion en cours…");
    try {
      const result = await port.load(source, url, origins);
      if (operation.current === id) {
        setError(!result.ok);
        setMessage(result.message);
      }
    } catch {
      if (operation.current === id) {
        setError(true);
        setMessage("Connexion impossible.");
      }
    } finally {
      if (operation.current === id) setBusy(false);
    }
  }
  async function close() {
    ++operation.current;
    setBusy(false);
    try {
      await port.close(source);
      setError(false);
      setMessage("Vue fermée.");
    } catch {
      setError(true);
      setMessage("Fermeture impossible.");
    }
  }
  async function external() {
    try {
      const result = await port.external(url);
      setError(!result.ok);
      setMessage(result.message);
    } catch {
      setError(true);
      setMessage("Ouverture impossible.");
    }
  }
  return (
    <section className="panel source" aria-label={title}>
      <div className="panel-header">
        <h2>{title}</h2>
        <form onSubmit={load}>
          <label htmlFor={source + "-url"}>URL de la source</label>
          <div className="actions">
            <input
              id={source + "-url"}
              className="ds-input"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://…"
              required
              disabled={busy}
            />
            <Button className="primary" type="submit" disabled={busy || !url}>
              Ouvrir
            </Button>
            <Button onClick={() => void close()}>Fermer</Button>
          </div>
          <label htmlFor={source + "-sso"}>
            Origines SSO supplémentaires (facultatif, séparées par espaces)
          </label>
          <input
            id={source + "-sso"}
            className="ds-input"
            value={origins}
            onChange={(e) => setOrigins(e.target.value)}
            disabled={busy}
          />
        </form>
        <div className="actions">
          <Button onClick={() => void external()} disabled={!url || busy}>
            Navigateur externe
          </Button>
          <p role="status" className={error ? "ds-status error" : "ds-status"}>
            {message}
          </p>
        </div>
      </div>
      <div ref={slot} className="remote-slot" aria-label={"Vue " + title}>
        La source s’affichera ici.
      </div>
    </section>
  );
}

function DocumentPanel({ port }: { port: WorkspacePort }) {
  const target = useRef<HTMLDivElement>(null);
  const [name, setName] = useState("");
  const [message, setMessage] = useState(
    "Sélectionner un DOCX local (20 Mio maximum).",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function choose() {
    if (busy) return;
    setBusy(true);
    setError(false);
    setMessage("Sélection du document…");
    try {
      const doc = await port.chooseDocument();
      if (!doc) {
        setMessage("Sélection annulée.");
        return;
      }
      setName(doc.name);
      setMessage("Lecture du document…");
      const node = target.current;
      if (!node) throw new Error();
      node.replaceChildren();
      await renderAsync(doc.bytes, node, undefined, {
        renderAltChunks: false,
        renderChanges: true,
      });
      setMessage(
        "Aperçu local — vérifier la fidélité dans Word si nécessaire.",
      );
    } catch {
      target.current?.replaceChildren();
      setError(true);
      setMessage(
        "Lecture impossible. Vérifier le format ou ouvrir le document dans Word.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function original() {
    try {
      const result = await port.openOriginal();
      setError(!result.ok);
      setMessage(result.message);
    } catch {
      setError(true);
      setMessage("Ouverture impossible.");
    }
  }
  return (
    <section className="panel document" aria-label="DAL Word">
      <div className="panel-header">
        <h2>DAL — Word</h2>
        <div className="actions">
          <Button
            className="primary"
            disabled={busy}
            onClick={() => void choose()}
          >
            Choisir un DOCX
          </Button>
          <Button disabled={!name || busy} onClick={() => void original()}>
            Ouvrir dans Word
          </Button>
        </div>
        <p className="filename">{name}</p>
        <p role="status" className={error ? "ds-status error" : "ds-status"}>
          {message}
        </p>
      </div>
      <div className="document-content" ref={target} />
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
          <p>Prototype 0.1.0 · Lecture locale · Sessions temporaires</p>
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
        <SourcePanel source="mega" title="MegaOPEX" port={port} />
        <SourcePanel source="confluence" title="Confluence" port={port} />
      </div>
    </main>
  );
}
