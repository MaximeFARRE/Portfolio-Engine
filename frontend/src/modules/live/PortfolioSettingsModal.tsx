import { useState } from "react";
import { X } from "lucide-react";
import {
  updateLivePortfolio,
  type LivePortfolioDetail,
  type LiveUpdatePortfolioRequest,
} from "../../api/client";
import { Panel } from "../../ui/Panel";

type SettingsForm = {
  name: string;
  lineup: string;
  profile_label: string;
  benchmark_id: string;
  management_fee_bps: string;
  transaction_fee_bps: string;
  drift_threshold_bps: string;
  status: "active" | "archived";
  notes: string;
};

export function PortfolioSettingsModal({
  detail,
  onSaved,
  onClose,
}: {
  detail: LivePortfolioDetail;
  onSaved: () => Promise<void>;
  onClose: () => void;
}) {
  const { portfolio } = detail;
  const [form, setForm] = useState<SettingsForm>({
    name: portfolio.name,
    lineup: portfolio.lineup ?? "",
    profile_label: portfolio.profile_label ?? "",
    benchmark_id: portfolio.benchmark_id ?? "",
    management_fee_bps: String(portfolio.management_fee_bps ?? 0),
    transaction_fee_bps: String(portfolio.transaction_fee_bps ?? 0),
    drift_threshold_bps: detail.drift_threshold_bps != null ? String(detail.drift_threshold_bps) : "",
    status: portfolio.status,
    notes: detail.notes ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const mgmt = Number(form.management_fee_bps);
    const tx = Number(form.transaction_fee_bps);
    const drift = form.drift_threshold_bps.trim() ? Number(form.drift_threshold_bps) : null;
    if (!Number.isFinite(mgmt) || mgmt < 0 || !Number.isFinite(tx) || tx < 0) {
      setError("Les frais doivent être des nombres positifs ou nuls.");
      return;
    }
    if (drift !== null && (!Number.isFinite(drift) || drift < 10)) {
      setError("Le seuil de dérive doit être au moins de 10 bps.");
      return;
    }
    const payload: LiveUpdatePortfolioRequest = {
      name: form.name.trim(),
      lineup: form.lineup.trim() || null,
      profile_label: form.profile_label.trim() || null,
      benchmark_id: form.benchmark_id.trim() || null,
      management_fee_bps: mgmt,
      transaction_fee_bps: tx,
      drift_threshold_bps: drift,
      status: form.status,
      notes: form.notes.trim() || null,
    };
    setBusy(true);
    try {
      await updateLivePortfolio(portfolio.id, payload);
      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Enregistrement impossible");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel
      title="Paramètres du portefeuille"
      actions={
        <button type="button" className="btn ghost" onClick={onClose} aria-label="Fermer">
          <X size={14} />
        </button>
      }
    >
      <form className="stack" style={{ gap: 12 }} onSubmit={handleSubmit}>
        {error && (
          <p role="alert" className="alert error">
            {error}
          </p>
        )}
        <div className="form-grid">
          <label className="field">
            <span>Nom</span>
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Statut</span>
            <select
              value={form.status}
              onChange={(e) =>
                setForm({ ...form, status: e.target.value as "active" | "archived" })
              }
            >
              <option value="active">Actif</option>
              <option value="archived">Archivé</option>
            </select>
          </label>
          <label className="field">
            <span>Gamme (optionnel)</span>
            <input
              value={form.lineup}
              onChange={(e) => setForm({ ...form, lineup: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Profil (optionnel)</span>
            <input
              value={form.profile_label}
              onChange={(e) => setForm({ ...form, profile_label: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Benchmark FDE (ID)</span>
            <input
              value={form.benchmark_id}
              onChange={(e) => setForm({ ...form, benchmark_id: e.target.value })}
              placeholder="Ex. MSCI_WORLD_NET_EUR"
            />
          </label>
          <label className="field">
            <span>Seuil de dérive (bps)</span>
            <input
              type="number"
              min={10}
              max={5000}
              step={10}
              value={form.drift_threshold_bps}
              onChange={(e) => setForm({ ...form, drift_threshold_bps: e.target.value })}
              placeholder="200"
            />
          </label>
          <label className="field">
            <span>Frais de gestion (bps / an)</span>
            <input
              type="number"
              min={0}
              max={500}
              step={1}
              value={form.management_fee_bps}
              onChange={(e) => setForm({ ...form, management_fee_bps: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Frais d&apos;arbitrage (bps)</span>
            <input
              type="number"
              min={0}
              max={500}
              step={1}
              value={form.transaction_fee_bps}
              onChange={(e) => setForm({ ...form, transaction_fee_bps: e.target.value })}
            />
          </label>
        </div>

        <label className="field">
          <span>Notes / Thèse de gestion</span>
          <textarea
            rows={3}
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
        </label>

        <div className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
          <button type="button" className="btn ghost" onClick={onClose}>
            Annuler
          </button>
          <button type="submit" className="btn primary" disabled={busy}>
            {busy ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      </form>
    </Panel>
  );
}
