import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";

type Props = {
  apiKey: string;
  active: boolean;
};

export function EmbeddedTerminal({ apiKey, active }: Props) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const termRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const startingRef = useRef(false);
  const autoStartedRef = useRef(false);
  const apiKeyRef = useRef(apiKey);
  const [elevated, setElevated] = useState<boolean | null>(null);
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState<string | null>(null);

  apiKeyRef.current = apiKey;

  useEffect(() => {
    void invoke<{ elevated: boolean }>("elevation_status").then((s) => setElevated(s.elevated));
  }, []);

  useEffect(() => {
    if (!active || !hostRef.current || termRef.current) return;
    const host = hostRef.current;

    const term = new Terminal({
      cursorBlink: true,
      fontSize: 13,
      fontFamily: "Cascadia Code, Consolas, ui-monospace, monospace",
      rightClickSelectsWord: true,
      theme: {
        background: "#0d0a07",
        foreground: "#fff7f0",
        cursor: "#ff3d8b",
        selectionBackground: "#3a1822",
        black: "#14110e",
        red: "#ff3d8b",
        green: "#7ec99a",
        yellow: "#e8b86d",
        blue: "#7eb8ff",
        magenta: "#ff3d8b",
        cyan: "#7eb8ff",
        white: "#fff7f0",
        brightBlack: "#8a7d72",
        brightRed: "#ff3d8b",
        brightGreen: "#7ec99a",
        brightYellow: "#e8b86d",
        brightBlue: "#7eb8ff",
        brightMagenta: "#ff3d8b",
        brightCyan: "#7eb8ff",
        brightWhite: "#fff7f0",
      },
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(host);
    fit.fit();
    termRef.current = term;
    fitRef.current = fit;

    const onData = term.onData((data) => {
      void invoke("write_shell", { data }).catch(() => undefined);
    });

    async function copySelection() {
      const text = term.getSelection();
      if (!text) return;
      try {
        await invoke("clipboard_write", { text });
      } catch {
        try {
          await navigator.clipboard.writeText(text);
        } catch {
          /* ignore */
        }
      }
    }

    async function pasteClipboard() {
      let text = "";
      try {
        text = await invoke<string>("clipboard_read");
      } catch {
        try {
          text = await navigator.clipboard.readText();
        } catch {
          return;
        }
      }
      if (!text) return;
      term.paste(text);
    }

    // Terminal convention: copy when there is a selection; otherwise Ctrl+C stays interrupt.
    term.attachCustomKeyEventHandler((ev) => {
      if (ev.type !== "keydown") return true;
      const key = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
      const mod = ev.ctrlKey || ev.metaKey;

      if (mod && key === "c" && term.hasSelection()) {
        void copySelection();
        return false;
      }
      if (mod && key === "v") {
        void pasteClipboard();
        return false;
      }
      if (mod && !ev.shiftKey && key === "Insert" && term.hasSelection()) {
        void copySelection();
        return false;
      }
      if (ev.shiftKey && !mod && key === "Insert") {
        void pasteClipboard();
        return false;
      }
      return true;
    });

    const onContextMenu = (ev: MouseEvent) => {
      ev.preventDefault();
      if (term.hasSelection()) {
        void copySelection();
      } else {
        void pasteClipboard();
      }
    };
    host.addEventListener("contextmenu", onContextMenu);

    const ro = new ResizeObserver(() => {
      fit.fit();
      const dims = fit.proposeDimensions();
      if (dims) {
        void invoke("resize_shell", { cols: dims.cols, rows: dims.rows }).catch(() => undefined);
      }
    });
    ro.observe(host);

    let unlistenOut: (() => void) | undefined;
    let unlistenExit: (() => void) | undefined;
    void listen<string>("shell-output", (ev) => {
      term.write(ev.payload);
    }).then((u) => {
      unlistenOut = u;
    });
    void listen("shell-exit", () => {
      setStatus("exited");
      startingRef.current = false;
      term.writeln("\r\n\x1b[90m· shell exited\x1b[0m");
    }).then((u) => {
      unlistenExit = u;
    });

    return () => {
      onData.dispose();
      host.removeEventListener("contextmenu", onContextMenu);
      ro.disconnect();
      unlistenOut?.();
      unlistenExit?.();
      void invoke("stop_shell").catch(() => undefined);
      term.dispose();
      termRef.current = null;
      fitRef.current = null;
      startingRef.current = false;
      autoStartedRef.current = false;
    };
  }, [active]);

  async function startShell() {
    if (startingRef.current || status === "running" || status === "starting") return;
    setError(null);
    startingRef.current = true;
    const elev = await invoke<{ elevated: boolean }>("elevation_status");
    setElevated(elev.elevated);
    fitRef.current?.fit();
    const dims = fitRef.current?.proposeDimensions() ?? { cols: 100, rows: 30 };
    setStatus("starting");
    try {
      await invoke("start_embedded_shell", {
        apiKey: apiKeyRef.current || null,
        cols: dims.cols,
        rows: dims.rows,
      });
      setStatus("running");
      termRef.current?.focus();
    } catch (e) {
      const msg = String(e);
      startingRef.current = false;
      if (msg.includes("shell already running")) {
        setStatus("running");
        return;
      }
      setStatus("error");
      setError(msg);
    }
  }

  useEffect(() => {
    if (!active || !termRef.current || autoStartedRef.current) return;
    autoStartedRef.current = true;
    const t = window.setTimeout(() => {
      void startShell();
    }, 150);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- auto-launch once when workspace opens
  }, [active]);

  async function restartAdmin() {
    setError(null);
    try {
      await invoke("restart_as_administrator");
    } catch (e) {
      setError(String(e));
    }
  }

  const showRestartShell = status === "exited" || status === "error";

  return (
    <div className="term-wrap">
      <div className="shell-bar">
        <span>
          * in-app shell
          {elevated === null ? "" : elevated ? " · admin" : ""}
          {status !== "idle" ? ` · ${status}` : ""}
          {" · Ctrl+C copy · Ctrl+V paste"}
        </span>
        <div className="row tight">
          {elevated === false && (
            <button type="button" className="ghost" onClick={() => void restartAdmin()}>
              Restart as administrator
            </button>
          )}
          {showRestartShell && (
            <button type="button" className="cta" onClick={() => void startShell()}>
              Restart shell
            </button>
          )}
        </div>
      </div>
      {error && <p className="error pad">{error}</p>}
      {status === "starting" && <p className="lede pad">Starting shell…</p>}
      <div className="term-host" ref={hostRef} />
    </div>
  );
}
