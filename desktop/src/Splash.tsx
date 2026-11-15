import { useEffect, useState } from "react";
import logoUrl from "./assets/logo.png";

export type SplashPhase = {
  id: string;
  label: string;
  status: "pending" | "active" | "done" | "error";
};

type Props = {
  phases: SplashPhase[];
  progress: number;
  subtitle?: string;
  error?: string | null;
};

export function SplashScreen({ phases, progress, subtitle, error }: Props) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const t = window.requestAnimationFrame(() => setVisible(true));
    return () => window.cancelAnimationFrame(t);
  }, []);

  return (
    <div className={`splash ${visible ? "splash-in" : ""}`} role="status" aria-live="polite">
      <div className="splash-glow splash-glow-a" aria-hidden />
      <div className="splash-glow splash-glow-b" aria-hidden />
      <div className="splash-grid" aria-hidden />

      <div className="splash-card">
        <div className="splash-logo-wrap">
          <span className="splash-ring" aria-hidden />
          <img className="splash-logo" src={logoUrl} alt="rae" width={112} height={112} />
        </div>

        <p className="splash-wordmark">rae</p>
        <p className="splash-tagline">reverse API engineer</p>

        <div className="splash-bar" aria-hidden>
          <div className="splash-bar-fill" style={{ width: `${Math.min(100, Math.max(0, progress))}%` }} />
        </div>

        <p className="splash-subtitle">{error ? error : subtitle || "Starting…"}</p>

        <ul className="splash-phases">
          {phases.map((p) => (
            <li key={p.id} className={`splash-phase splash-phase-${p.status}`}>
              <span className="splash-phase-dot" aria-hidden />
              <span>{p.label}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
