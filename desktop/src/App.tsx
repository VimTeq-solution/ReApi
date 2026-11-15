import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { EmbeddedTerminal } from "./Terminal";
import { VaultPanel } from "./Vault";
import { SplashScreen, type SplashPhase } from "./Splash";
import { useDialogs } from "./ui/dialogs";
import logoUrl from "./assets/logo.png";
import "./App.css";

function BrandMark() {
  return (
    <div className="brand">
      <img className="brand-logo" src={logoUrl} alt="" width={28} height={28} />
      <span className="word">rae</span>
      <span className="tag">desktop</span>
    </div>
  );
}

type Check = { name: string; status: string; message: string };
type DoctorReport = {
  ready: boolean;
  sdk: string;
  agent_provider: string;
  opencode_provider?: string;
  opencode_model?: string;
  local_llm?: boolean;
  onboarding_complete: boolean;
  checks: Check[];
  chrome_guide: { url: string; steps: { id: string; title: string; detail: string }[] };
  error: string | null;
};

type LocalProvider = {
  id: string;
  label: string;
  default_port: number;
  hint: string;
};

type LocalModel = { id: string; label: string; detail: string };

type AuthMode = "cloud" | "local";

type StepId = "welcome" | "auth" | "chrome" | "verify" | "workspace";

const STEPS: { id: StepId; label: string }[] = [
  { id: "welcome", label: "Welcome" },
  { id: "auth", label: "Model" },
  { id: "chrome", label: "Chrome" },
  { id: "verify", label: "Verify" },
  { id: "workspace", label: "Shell" },
];

const API_KEY_STORAGE = "rae.desktop.apiKey";
const AUTH_MODE_STORAGE = "rae.desktop.authMode";
const LOCAL_PROVIDER_STORAGE = "rae.desktop.localProvider";
const LOCAL_PORT_STORAGE = "rae.desktop.localPort";
const LOCAL_MODEL_STORAGE = "rae.desktop.localModel";

function statusColor(status: string) {
  if (status === "ok") return "ok";
  if (status === "warn") return "warn";
  return "err";
}

function loadStoredApiKey(): string {
  try {
    return localStorage.getItem(API_KEY_STORAGE) ?? "";
  } catch {
    return "";
  }
}

function persistApiKey(value: string) {
  try {
    if (value.trim()) {
      localStorage.setItem(API_KEY_STORAGE, value);
    } else {
      localStorage.removeItem(API_KEY_STORAGE);
    }
  } catch {
    /* ignore quota / private mode */
  }
}

function loadStoredAuthMode(): AuthMode {
  try {
    return localStorage.getItem(AUTH_MODE_STORAGE) === "local" ? "local" : "cloud";
  } catch {
    return "cloud";
  }
}

function persistLocal(key: string, value: string) {
  try {
    if (value) localStorage.setItem(key, value);
    else localStorage.removeItem(key);
  } catch {
    /* ignore */
  }
}

const BOOT_PHASES: SplashPhase[] = [
  { id: "session", label: "Restore session", status: "pending" },
  { id: "elevation", label: "Check privileges", status: "pending" },
  { id: "doctor", label: "Run doctor checks", status: "pending" },
  { id: "vault", label: "Load created APIs", status: "pending" },
  { id: "ready", label: "Open workspace", status: "pending" },
];

function markPhase(phases: SplashPhase[], id: string, status: SplashPhase["status"]): SplashPhase[] {
  return phases.map((p) => (p.id === id ? { ...p, status } : p));
}

function App() {
  const { confirm, toast } = useDialogs();
  const [bootstrapped, setBootstrapped] = useState(false);
  const [splashPhases, setSplashPhases] = useState<SplashPhase[]>(BOOT_PHASES);
  const [splashProgress, setSplashProgress] = useState(6);
  const [splashSubtitle, setSplashSubtitle] = useState("Warming up…");
  const [splashError, setSplashError] = useState<string | null>(null);
  const [step, setStep] = useState<StepId>("welcome");
  const [apiKey, setApiKey] = useState(loadStoredApiKey);
  const [authMode, setAuthMode] = useState<AuthMode>(loadStoredAuthMode);
  const [localProviders, setLocalProviders] = useState<LocalProvider[]>([]);
  const [localProvider, setLocalProvider] = useState(() => {
    try {
      return localStorage.getItem(LOCAL_PROVIDER_STORAGE) ?? "ollama";
    } catch {
      return "ollama";
    }
  });
  const [localPort, setLocalPort] = useState(() => {
    try {
      return localStorage.getItem(LOCAL_PORT_STORAGE) ?? "11434";
    } catch {
      return "11434";
    }
  });
  const [localModels, setLocalModels] = useState<LocalModel[]>([]);
  const [localModel, setLocalModel] = useState(() => {
    try {
      return localStorage.getItem(LOCAL_MODEL_STORAGE) ?? "";
    } catch {
      return "";
    }
  });
  const [localSaved, setLocalSaved] = useState(false);
  const [modelsBusy, setModelsBusy] = useState(false);
  const [report, setReport] = useState<DoctorReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const finishingRef = useRef(false);

  const stepIndex = STEPS.findIndex((s) => s.id === step);
  const setupDone = Boolean(report?.onboarding_complete);

  const refreshDoctor = useCallback(
    async (strict = true) => {
      setBusy(true);
      setError(null);
      try {
        const data = await invoke<DoctorReport>("doctor", {
          strict,
          headless: false,
          apiKey: apiKey || null,
        });
        setReport(data);
        return data;
      } catch (e) {
        setError(String(e));
        return null;
      } finally {
        setBusy(false);
      }
    },
    [apiKey],
  );

  useEffect(() => {
    let cancelled = false;
    const started = performance.now();
    const minSplashMs = 1400;

    void (async () => {
      try {
        setSplashSubtitle("Restoring your session…");
        setSplashPhases((p) => markPhase(p, "session", "active"));
        const key = loadStoredApiKey();
        if (!cancelled) {
          setApiKey(key);
          setSplashProgress(18);
          setSplashPhases((p) => markPhase(markPhase(p, "session", "done"), "elevation", "active"));
        }

        setSplashSubtitle("Checking administrator status…");
        await invoke<{ elevated: boolean }>("elevation_status");
        if (cancelled) return;
        setSplashProgress(36);
        setSplashPhases((p) => markPhase(markPhase(p, "elevation", "done"), "doctor", "active"));

        setSplashSubtitle("Running environment doctor…");
        const data = await invoke<DoctorReport>("doctor", {
          strict: false,
          headless: false,
          apiKey: key || null,
        });
        if (cancelled) return;
        setReport(data);
        if (data.onboarding_complete) {
          setStep("workspace");
        }
        setSplashProgress(68);
        setSplashPhases((p) => markPhase(markPhase(p, "doctor", "done"), "vault", "active"));

        setSplashSubtitle("Loading created APIs…");
        await invoke("apis_list").catch(() => []);
        if (cancelled) return;
        setSplashProgress(88);
        setSplashPhases((p) => markPhase(markPhase(p, "vault", "done"), "ready", "active"));

        setSplashSubtitle(data.onboarding_complete ? "Opening shell…" : "Opening setup…");
        const elapsed = performance.now() - started;
        if (elapsed < minSplashMs) {
          await new Promise((r) => setTimeout(r, minSplashMs - elapsed));
        }
        if (cancelled) return;
        setSplashProgress(100);
        setSplashPhases((p) => markPhase(p, "ready", "done"));
        setSplashSubtitle("Ready");
        await new Promise((r) => setTimeout(r, 220));
        if (!cancelled) setBootstrapped(true);
      } catch (e) {
        if (cancelled) return;
        setSplashError(String(e));
        setSplashSubtitle("Startup failed");
        setSplashPhases((p) =>
          p.map((phase) =>
            phase.status === "active" ? { ...phase, status: "error" as const } : phase,
          ),
        );
        // Still enter the app so the user can recover / reset.
        await new Promise((r) => setTimeout(r, 900));
        if (!cancelled) setBootstrapped(true);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    persistApiKey(apiKey);
  }, [apiKey]);

  useEffect(() => {
    persistLocal(AUTH_MODE_STORAGE, authMode);
  }, [authMode]);

  useEffect(() => {
    persistLocal(LOCAL_PROVIDER_STORAGE, localProvider);
  }, [localProvider]);

  useEffect(() => {
    persistLocal(LOCAL_PORT_STORAGE, localPort);
  }, [localPort]);

  useEffect(() => {
    persistLocal(LOCAL_MODEL_STORAGE, localModel);
  }, [localModel]);

  useEffect(() => {
    if (step !== "auth") return;
    void invoke<{ providers: LocalProvider[] }>("local_llm_providers")
      .then((data) => setLocalProviders(data.providers ?? []))
      .catch(() =>
        setLocalProviders([
          { id: "ollama", label: "Ollama", default_port: 11434, hint: "Default port 11434" },
          { id: "llamacpp", label: "llama.cpp", default_port: 8080, hint: "OpenAI-compatible · port 8080" },
        ]),
      );
  }, [step]);

  const selectedProviderMeta = useMemo(
    () => localProviders.find((p) => p.id === localProvider),
    [localProviders, localProvider],
  );

  function selectLocalProvider(id: string) {
    setLocalProvider(id);
    setLocalModels([]);
    setLocalModel("");
    setLocalSaved(false);
    const meta = localProviders.find((p) => p.id === id);
    if (meta) setLocalPort(String(meta.default_port));
  }

  async function discoverLocalModels() {
    setModelsBusy(true);
    setError(null);
    setLocalSaved(false);
    try {
      const portNum = Number.parseInt(localPort, 10);
      const data = await invoke<{ models: LocalModel[]; base_url: string }>("local_llm_list", {
        provider: localProvider,
        host: "127.0.0.1",
        port: Number.isFinite(portNum) ? portNum : null,
      });
      const models = data.models ?? [];
      setLocalModels(models);
      if (models.length === 0) {
        setLocalModel("");
        setError(
          localProvider === "ollama"
            ? "No compatible Ollama models (need tool calling + ≥64k context). Pull one, then retry."
            : "No models found on that server. Start llama.cpp with a loaded model, then retry.",
        );
      } else if (!models.some((m) => m.id === localModel)) {
        setLocalModel(models[0].id);
      }
    } catch (e) {
      setLocalModels([]);
      setLocalModel("");
      setError(String(e));
    } finally {
      setModelsBusy(false);
    }
  }

  async function continueCloud() {
    if (!apiKey.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await invoke("local_llm_use_cloud", { sdk: "claude" });
      setAuthMode("cloud");
      setStep("chrome");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function saveLocalAndContinue() {
    if (!localModel.trim()) {
      setError("Select a model from the list first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const portNum = Number.parseInt(localPort, 10);
      await invoke("local_llm_save", {
        provider: localProvider,
        model: localModel.trim(),
        host: "127.0.0.1",
        port: Number.isFinite(portNum) ? portNum : null,
      });
      setLocalSaved(true);
      setAuthMode("local");
      setStep("chrome");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const chromeOk = useMemo(
    () => report?.checks.some((c) => c.name === "chrome-mcp:auto-connect" && c.status === "ok"),
    [report],
  );

  async function openChrome() {
    setError(null);
    try {
      await invoke("open_chrome_remote_debugging");
    } catch (e) {
      setError(String(e));
    }
  }

  const finishOnboarding = useCallback(async () => {
    if (finishingRef.current) return;
    finishingRef.current = true;
    setBusy(true);
    setError(null);
    try {
      const data = await invoke<DoctorReport>("doctor", {
        strict: true,
        headless: false,
        apiKey: apiKey || null,
      });
      setReport(data);
      if (!data.ready) {
        finishingRef.current = false;
        return;
      }
      await invoke("mark_onboarding_complete");
      persistApiKey(apiKey);
      setStep("workspace");
      const refreshed = await invoke<DoctorReport>("doctor", {
        strict: false,
        headless: false,
        apiKey: apiKey || null,
      });
      setReport(refreshed);
    } catch (e) {
      setError(String(e));
      finishingRef.current = false;
    } finally {
      setBusy(false);
    }
  }, [apiKey]);

  useEffect(() => {
    if (step !== "verify" || !report?.ready || setupDone || finishingRef.current) return;
    void finishOnboarding();
  }, [step, report?.ready, setupDone, finishOnboarding]);

  useEffect(() => {
    if (step !== "verify" || setupDone || finishingRef.current) return;
    void refreshDoctor(true);
  }, [step]); // eslint-disable-line react-hooks/exhaustive-deps -- enter verify once

  async function resetSetup() {
    const ok = await confirm({
      title: "Reset setup wizard?",
      message: "You’ll go through model, Chrome, and verify again. Your saved API key stays in this browser until you clear it.",
      confirmLabel: "Reset wizard",
      cancelLabel: "Cancel",
      tone: "danger",
    });
    if (!ok) return;
    setError(null);
    setBusy(true);
    finishingRef.current = false;
    try {
      await invoke("stop_shell").catch(() => undefined);
      const data = await invoke<DoctorReport>("reset_onboarding");
      setReport(data);
      setStep("welcome");
      toast({ title: "Setup reset", message: "Wizard opened from the start.", tone: "success" });
    } catch (e) {
      toast({ title: "Reset failed", message: String(e), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  if (!bootstrapped) {
    return (
      <SplashScreen
        phases={splashPhases}
        progress={splashProgress}
        subtitle={splashSubtitle}
        error={splashError}
      />
    );
  }

  return (
    <div className="app">
      <header className="top">
        <BrandMark />
        {step !== "workspace" && (
          <nav className="rail" aria-label="Setup steps">
            {STEPS.filter((s) => s.id !== "workspace").map((s, i) => (
              <button
                key={s.id}
                type="button"
                className={`rail-item ${s.id === step ? "active" : ""} ${i < stepIndex ? "done" : ""}`}
                onClick={() => setStep(s.id)}
              >
                <span className="glyph">{i < stepIndex ? "●" : s.id === step ? "◐" : "○"}</span>
                {s.label}
              </button>
            ))}
          </nav>
        )}
        {step === "workspace" && (
          <nav className="rail" aria-label="Workspace">
            <span className="rail-item active done">
              <span className="glyph">●</span>
              Shell
            </span>
          </nav>
        )}
      </header>

      <main className="main">
        {step === "welcome" && (
          <section className="panel welcome">
            <img className="hero-logo" src={logoUrl} alt="rae" width={120} height={120} />
            <h1>Turn websites into APIs</h1>
            <p className="lede">
              Connect a cloud API key or a local model (Ollama / llama.cpp), enable Chrome remote debugging, then run
              the reverse-api-engineer shell. Generated clients land in the Created APIs vault.
            </p>
            <button type="button" className="cta" onClick={() => setStep("auth")}>
              Start setup
            </button>
          </section>
        )}

        {step === "auth" && (
          <section className="panel">
            <h1>Choose a model</h1>
            <p className="lede">
              Use a cloud Anthropic key, or connect a local OpenAI-compatible server and pick a model from the dropdown.
            </p>
            <div className="mode-toggle" role="tablist" aria-label="Auth mode">
              <button
                type="button"
                role="tab"
                aria-selected={authMode === "cloud"}
                className={`mode-btn ${authMode === "cloud" ? "active" : ""}`}
                onClick={() => setAuthMode("cloud")}
              >
                Cloud API key
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={authMode === "local"}
                className={`mode-btn ${authMode === "local" ? "active" : ""}`}
                onClick={() => setAuthMode("local")}
              >
                Local model
              </button>
            </div>

            {authMode === "cloud" && (
              <>
                <label className="field">
                  <span>ANTHROPIC_API_KEY</span>
                  <input
                    type="password"
                    autoComplete="off"
                    placeholder="sk-ant-…"
                    value={apiKey}
                    onChange={(e) => setApiKey(e.target.value)}
                  />
                </label>
                <div className="row">
                  <button type="button" className="ghost" onClick={() => setStep("welcome")}>
                    Back
                  </button>
                  <button
                    type="button"
                    className="cta"
                    disabled={busy || !apiKey.trim()}
                    onClick={() => void continueCloud()}
                  >
                    {busy ? "Saving…" : "Continue"}
                  </button>
                </div>
              </>
            )}

            {authMode === "local" && (
              <>
                <label className="field">
                  <span>Provider</span>
                  <select
                    value={localProvider}
                    onChange={(e) => selectLocalProvider(e.target.value)}
                  >
                    {(localProviders.length
                      ? localProviders
                      : [
                          { id: "ollama", label: "Ollama", default_port: 11434, hint: "" },
                          { id: "llamacpp", label: "llama.cpp", default_port: 8080, hint: "" },
                        ]
                    ).map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                  {selectedProviderMeta?.hint && <span className="field-hint">{selectedProviderMeta.hint}</span>}
                </label>
                <label className="field">
                  <span>Port (127.0.0.1)</span>
                  <input
                    type="number"
                    min={1}
                    max={65535}
                    inputMode="numeric"
                    value={localPort}
                    onChange={(e) => {
                      setLocalPort(e.target.value);
                      setLocalModels([]);
                      setLocalModel("");
                      setLocalSaved(false);
                    }}
                  />
                </label>
                <div className="row">
                  <button type="button" className="ghost" disabled={modelsBusy} onClick={() => void discoverLocalModels()}>
                    {modelsBusy ? "Finding models…" : "Find models"}
                  </button>
                </div>
                <label className="field">
                  <span>Model</span>
                  <select
                    value={localModel}
                    disabled={localModels.length === 0}
                    onChange={(e) => {
                      setLocalModel(e.target.value);
                      setLocalSaved(false);
                    }}
                  >
                    {localModels.length === 0 ? (
                      <option value="">Find models first…</option>
                    ) : (
                      localModels.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label}
                          {m.detail ? ` (${m.detail})` : ""}
                        </option>
                      ))
                    )}
                  </select>
                </label>
                {localSaved && (
                  <p className="chip ok">
                    Saved {localProvider}/{localModel} — continue when ready
                  </p>
                )}
                <div className="row">
                  <button type="button" className="ghost" onClick={() => setStep("welcome")}>
                    Back
                  </button>
                  <button
                    type="button"
                    className="cta"
                    disabled={busy || !localModel.trim()}
                    onClick={() => void saveLocalAndContinue()}
                  >
                    {busy ? "Saving…" : "Save & continue"}
                  </button>
                </div>
              </>
            )}
          </section>
        )}

        {step === "chrome" && (
          <section className="panel">
            <h1>Enable Chrome remote debugging</h1>
            <p className="lede">
              Needed for headed <code>chrome-mcp</code> agent mode. Chrome 146+.
            </p>
            <ol className="steps">
              {(report?.chrome_guide.steps ?? []).map((s) => (
                <li key={s.id}>
                  <strong>{s.title}</strong>
                  <span>{s.detail}</span>
                </li>
              ))}
            </ol>
            <div className="row">
              <button type="button" className="ghost" onClick={() => void openChrome()}>
                Open chrome://inspect
              </button>
              <button type="button" className="ghost" disabled={busy} onClick={() => void refreshDoctor(true)}>
                {busy ? "Checking…" : "Recheck"}
              </button>
              <button type="button" className="cta" onClick={() => setStep("verify")}>
                Continue
              </button>
            </div>
            <p className={`chip ${chromeOk ? "ok" : "err"}`}>
              {chromeOk ? "Chrome auto-connect OK" : "Chrome auto-connect not ready yet"}
            </p>
          </section>
        )}

        {step === "verify" && (
          <section className="panel">
            <h1>Verify setup</h1>
            <p className="lede">
              {report?.ready
                ? "All checks passed — opening the shell…"
                : "Fix any red checks below. When everything is green, the shell opens automatically."}
            </p>
            <ul className="checks">
              {(report?.checks ?? []).map((c) => (
                <li key={c.name} className={statusColor(c.status)}>
                  <span className="badge">{c.status}</span>
                  <span className="name">{c.name}</span>
                  <span className="msg">{c.message}</span>
                </li>
              ))}
            </ul>
            <div className="row">
              <button type="button" className="ghost" disabled={busy} onClick={() => void refreshDoctor(true)}>
                {busy ? "Checking…" : "Run doctor"}
              </button>
            </div>
          </section>
        )}

        {step === "workspace" && (
          <section className="workspace">
            <div className="shell-pane">
              <EmbeddedTerminal apiKey={apiKey} active={step === "workspace"} />
            </div>
            <aside className="side vault-side">
              <div className="vault-panel-slot">
                <VaultPanel />
              </div>
              <details className="side-tools">
                <summary>Settings & doctor</summary>
                <pre className="doctor-pre side-pre">
                  {report ? report.checks.map((c) => `${c.status.padEnd(5)} ${c.name}`).join("\n") : "—"}
                </pre>
                <button type="button" className="ghost" disabled={busy} onClick={() => void refreshDoctor(false)}>
                  Refresh doctor
                </button>
                <button type="button" className="ghost" onClick={() => void openChrome()}>
                  Chrome setup
                </button>
              {report?.local_llm ? (
                <p className="chip ok">
                  Local · {report.opencode_provider}/{report.opencode_model}
                </p>
              ) : (
                <label className="field compact">
                  <span>ANTHROPIC_API_KEY</span>
                  <input
                    type="password"
                    autoComplete="off"
                    placeholder="sk-ant-…"
                    value={apiKey}
                    onChange={(e) => setApiKey(e.target.value)}
                  />
                </label>
              )}
              <button type="button" className="ghost" onClick={() => setStep("auth")}>
                Change model / key
              </button>
                <button type="button" className="ghost danger" disabled={busy} onClick={() => void resetSetup()}>
                  Reset setup wizard
                </button>
              </details>
            </aside>
          </section>
        )}

        {error && step !== "workspace" && <p className="error">{error}</p>}
      </main>
    </div>
  );
}

export default App;
