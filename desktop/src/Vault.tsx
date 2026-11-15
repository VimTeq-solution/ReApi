import { useCallback, useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { useDialogs } from "./ui/dialogs";

type SavedApi = {
  runId: string;
  name: string;
  prompt: string;
  url?: string | null;
  mode?: string | null;
  model?: string | null;
  language?: string | null;
  timestamp?: string | null;
  scriptPath?: string | null;
  scriptDir?: string | null;
  exists: boolean;
};

type ApiDetail = {
  api: SavedApi;
  clientSource?: string | null;
  exampleUsage?: string | null;
  readme?: string | null;
  howToUse: string[];
  files: string[];
};

/** Vault of every generated / attempted API client. */
export function VaultPanel() {
  const { confirm, toast } = useDialogs();
  const [apis, setApis] = useState<SavedApi[]>([]);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ApiDetail | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setApis(await invoke<SavedApi[]>("apis_list"));
    } catch (e) {
      toast({ title: "Vault", message: String(e), tone: "error" });
    }
  }, [toast]);

  useEffect(() => {
    void refresh();
    const id = window.setInterval(() => {
      void refresh();
    }, 5000);
    return () => window.clearInterval(id);
  }, [refresh]);

  async function toggle(runId: string) {
    if (expandedId === runId) {
      setExpandedId(null);
      setDetail(null);
      return;
    }
    setBusy(true);
    try {
      const d = await invoke<ApiDetail>("apis_detail", { runId });
      setDetail(d);
      setExpandedId(runId);
    } catch (e) {
      toast({ title: "Vault", message: String(e), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function forget(runId: string) {
    const api = apis.find((a) => a.runId === runId);
    const ok = await confirm({
      title: "Hide from vault?",
      message: api
        ? `Remove “${api.name}” from the vault list. Files on disk are kept.`
        : "Hide this API from the vault? Files on disk are kept.",
      confirmLabel: "Hide",
      cancelLabel: "Keep",
      tone: "danger",
    });
    if (!ok) return;
    try {
      await invoke("apis_forget", { runId });
      if (expandedId === runId) {
        setExpandedId(null);
        setDetail(null);
      }
      await refresh();
      toast({ title: "Hidden", message: "Removed from vault. Files on disk were kept.", tone: "success" });
    } catch (e) {
      toast({ title: "Could not hide", message: String(e), tone: "error" });
    }
  }

  async function openPath(path: string) {
    try {
      await invoke("apis_open_folder", { path });
    } catch (e) {
      toast({ title: "Open folder", message: String(e), tone: "error" });
    }
  }

  const readyCount = apis.filter((a) => a.exists).length;

  return (
    <div className="vault">
      <div className="vault-head">
        <div>
          <h2>API Vault</h2>
          <p className="dim vault-hint">
            {apis.length === 0
              ? "Built clients appear here automatically."
              : `${readyCount} ready · ${apis.length} total`}
          </p>
        </div>
        <button type="button" className="ghost" disabled={busy} onClick={() => void refresh()}>
          Refresh
        </button>
      </div>

      <ul className="vault-list">
        {apis.length === 0 && (
          <li className="dim empty">
            No APIs yet. Run a capture in the shell — finished clients land here for reuse.
          </li>
        )}
        {apis.map((api) => {
          const open = expandedId === api.runId;
          const d = open ? detail : null;
          return (
            <li key={api.runId} className={`vault-item ${api.exists ? "ready" : "missing"}`}>
              <button type="button" className="vault-summary" onClick={() => void toggle(api.runId)}>
                <span className="chev">{open ? "▾" : "▸"}</span>
                <span className="v-name">{api.name}</span>
                <span className="v-meta">
                  {api.exists ? api.language || "client" : "incomplete"}
                  {api.url ? ` · ${api.url.replace(/^https?:\/\//, "")}` : ""}
                </span>
              </button>
              <div className="vault-actions">
                <button
                  type="button"
                  className="icon-btn danger"
                  title="Hide from vault"
                  onClick={() => void forget(api.runId)}
                >
                  ⌫
                </button>
              </div>
              {open && d && (
                <div className="vault-expand">
                  <p className="tiny dim">run {d.api.runId}</p>
                  {d.api.url && <p className="tiny">URL: {d.api.url}</p>}
                  {d.api.model && <p className="tiny">Model: {d.api.model}</p>}
                  {d.api.timestamp && <p className="tiny">When: {d.api.timestamp}</p>}
                  {d.files.length > 0 && <p className="tiny">Files: {d.files.join(", ")}</p>}

                  {d.api.exists ? (
                    <>
                      <h3 className="vault-section">How to use</h3>
                      <ol className="how-to">
                        {d.howToUse.map((line) => (
                          <li key={line}>
                            <code>{line}</code>
                          </li>
                        ))}
                      </ol>

                      {d.readme && (
                        <>
                          <h3 className="vault-section">README</h3>
                          <pre className="code-block">{d.readme}</pre>
                        </>
                      )}

                      {d.exampleUsage && (
                        <>
                          <h3 className="vault-section">Example usage</h3>
                          <pre className="code-block">{d.exampleUsage}</pre>
                        </>
                      )}

                      {d.clientSource && (
                        <>
                          <h3 className="vault-section">Generated client</h3>
                          <pre className="code-block">{d.clientSource}</pre>
                        </>
                      )}
                    </>
                  ) : (
                    <p className="dim tiny">
                      This run started but no client files were written yet (often auth/credits). Re-run in the shell
                      to finish it — it will show here when ready.
                    </p>
                  )}

                  <div className="row tight">
                    {d.api.scriptDir && (
                      <button type="button" className="cta" onClick={() => void openPath(d.api.scriptDir!)}>
                        Open folder
                      </button>
                    )}
                    {d.api.scriptPath && d.api.exists && (
                      <button type="button" className="ghost" onClick={() => void openPath(d.api.scriptPath!)}>
                        Open client file
                      </button>
                    )}
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
