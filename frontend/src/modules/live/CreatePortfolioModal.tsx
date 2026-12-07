import { useState } from "react";
import { Plus, Trash2, X } from "lucide-react";
import {
  createLivePortfolio,
  type LiveCreatePortfolioRequest,
  type LiveHoldingTarget,
  type LivePortfolioDetail,
  type LivePortfolioSummary,
} from "../../api/client";
import { Panel } from "../../ui/Panel";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { MANAGEMENT_TYPE_LABELS, todayIso } from "./model";

type FormState = {
  name: string;
  management_type: LiveCreatePortfolioRequest["management_type"];
  lineup: string;
  profile_label: string;
  currency: string;
  inception_date: string;
  management_fee_bps: string;
  transaction_fee_bps: string;
  drift_threshold_bps: string;
  benchmark_id: string;
  notes: string;
  holdings: LiveHoldingTarget[];
};

const INITIAL_FORM: FormState = {
  name: "",
  management_type: "classic",
  lineup: "",
  profile_label: "",
  currency: "EUR",
  inception_date: todayIso(),
  management_fee_bps: "0",
  transaction_fee_bps: "0",
  drift_threshold_bps: "200",
  benchmark_id: "",
  notes: "",
  holdings: [],
};

export function CreatePortfolioModal({
  existingPortfolios,
  onCreated,
  onCancel,
}: {
  existingPortfolios: LivePortfolioSummary[];
  onCreated: (detail: LivePortfolioDetail) => void;
  onCancel: () => void;
}) {
  const [form, setForm] = useState<FormState>(INITIAL_FORM);
  const [sleevePick, setSleevePick] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const totalWeight = form.holdings.reduce((acc, h) => acc + h.weight, 0);
  const cashWeight = Math.max(0, 1 - totalWeight);

  const addHolding = (id: string, kind: "fund" | "sleeve") => {
    if (!id || form.holdings.some((h) => h.id === id && h.kind === kind)) return;
    const remaining = Math.max(0.05, Math.round(Math.max(0, 1 - totalWeight) * 100) / 100);
    setForm((prev) => ({
      ...prev,
      holdings: [...prev.holdings, { id, kind, weight: Math.min(1, remaining) }],
    }));
  };

  const updateWeight = (index: number, pctStr: string) => {
    const pct = Number(pctStr);
    if (!Number.isFinite(pct)) return;
    setForm((prev) => ({
      ...prev,
      holdings: prev.holdings.map((h, i) =>
        i === index ? { ...h, weight: Math.max(0, Math.min(1, pct / 100)) } : h,
      ),
    }));
  };

  const removeHolding = (index: number) => {
    setForm((prev) => ({
      ...prev,
      holdings: prev.holdings.filter((_, i) => i !== index),
    }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!form.name.trim()) {
      setError("Le nom de la stratégie est obligatoire.");
      return;
    }
    if (form.management_type === "benchmarked" && !form.benchmark_id.trim()) {
      setError("Un benchmark est obligatoire pour une gestion benchmarkée.");
      return;
    }
    if (!form.holdings.length) {
      setError("Ajoutez au moins un fonds ou une poche.");
      return;
    }
    if (totalWeight > 1.0001) {
      setError("La somme des poids ne peut pas dépasser 100 %.");
      return;
    }

    setSubmitting(true);
    try {
      const payload: LiveCreatePortfolioRequest = {
        name: form.name.trim(),
        management_type: form.management_type,
        lineup: form.lineup.trim() || null,
        profile_label: form.profile_label.trim() || null,
        currency: form.currency.trim().toUpperCase() || "EUR",
        inception_date: form.inception_date,
        initial_nav: 100.0,
        management_fee_bps: Number(form.management_fee_bps) || 0,
        transaction_fee_bps: Number(form.transaction_fee_bps) || 0,
        drift_threshold_bps: form.drift_threshold_bps ? Number(form.drift_threshold_bps) : null,
        benchmark_id: form.benchmark_id.trim() || null,
        indicator_ids: [],
        notes: form.notes.trim() || null,
        initial_holdings: form.holdings.filter((h) => h.weight > 0),
      };
      const created = await createLivePortfolio(payload);
      onCreated(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de la création");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Panel
      title="Nouvelle stratégie live"
      actions={
        <button type="button" className="btn ghost" onClick={onCancel}>
          <X size={15} /> Fermer
        </button>
      }
    >
      <form className="stack" onSubmit={handleSubmit} style={{ gap: 14 }}>
        {error && (
          <p role="alert" className="alert error">
            {error}
          </p>
        )}

        <div className="form-grid">
          <label className="field">
            <span>Nom de la stratégie *</span>
            <input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Ex. Profil Équilibré V4"
              required
            />
          </label>
          <label className="field">
            <span>Type de gestion *</span>
            <select
              value={form.management_type}
              onChange={(e) =>
                setForm({
                  ...form,
                  management_type: e.target.value as FormState["management_type"],
                })
              }
            >
              {(Object.keys(MANAGEMENT_TYPE_LABELS) as FormState["management_type"][]).map((k) => (
                <option key={k} value={k}>
                  {MANAGEMENT_TYPE_LABELS[k]}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Gamme / Version (libre)</span>
            <input
              value={form.lineup}
              onChange={(e) => setForm({ ...form, lineup: e.target.value })}
              placeholder="Ex. Profils V4, Poches Actions…"
            />
          </label>
          <label className="field">
            <span>Étiquette profil (optionnel)</span>
            <input
              value={form.profile_label}
              onChange={(e) => setForm({ ...form, profile_label: e.target.value })}
              placeholder="Ex. Prudent, Équilibré, Dynamique…"
            />
          </label>
          <label className="field">
            <span>Date de lancement *</span>
            <input
              type="date"
              value={form.inception_date}
              onChange={(e) => setForm({ ...form, inception_date: e.target.value })}
              required
            />
          </label>
          <label className="field">
            <span>Devise</span>
            <select
              value={form.currency}
              onChange={(e) => setForm({ ...form, currency: e.target.value })}
            >
              <option value="EUR">EUR</option>
              <option value="USD">USD</option>
              <option value="GBP">GBP</option>
            </select>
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
            <span>Frais de transaction (bps)</span>
            <input
              type="number"
              min={0}
              max={500}
              step={1}
              value={form.transaction_fee_bps}
              onChange={(e) => setForm({ ...form, transaction_fee_bps: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Seuil d&apos;alerte drift (bps)</span>
            <input
              type="number"
              min={10}
              max={5000}
              step={10}
              value={form.drift_threshold_bps}
              onChange={(e) => setForm({ ...form, drift_threshold_bps: e.target.value })}
            />
          </label>
          <label className="field">
            <span>
              Benchmark FDE {form.management_type === "benchmarked" ? "*" : "(optionnel)"}
            </span>
            <input
              value={form.benchmark_id}
              onChange={(e) => setForm({ ...form, benchmark_id: e.target.value })}
              placeholder="Ex. MSCI_WORLD_NET_USD"
            />
          </label>
        </div>

        <div className="stack" style={{ gap: 8 }}>
          <strong>Allocation initiale (fonds FDE et/ou poches existantes)</strong>
          <SeriesSearch
            selected={form.holdings.filter((h) => h.kind === "fund").map((h) => h.id)}
            onSelect={(id) => addHolding(id, "fund")}
            allowIndexProxy
            idleEmpty
            label="Ajouter un fonds FDE"
            placeholder="Rechercher un fonds ou ETF dans FDE…"
          />

          {existingPortfolios.length > 0 && (
            <div className="row" style={{ gap: 8, alignItems: "center" }}>
              <select
                value={sleevePick}
                onChange={(e) => setSleevePick(e.target.value)}
                style={{ flex: 1 }}
              >
                <option value="">Ajouter une stratégie existante comme poche…</option>
                {existingPortfolios
                  .filter((p) => p.status === "active")
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      [Poche] {p.name} ({MANAGEMENT_TYPE_LABELS[p.management_type]})
                    </option>
                  ))}
              </select>
              <button
                type="button"
                className="btn secondary"
                disabled={!sleevePick}
                onClick={() => {
                  addHolding(sleevePick, "sleeve");
                  setSleevePick("");
                }}
              >
                <Plus size={14} /> Ajouter poche
              </button>
            </div>
          )}

          {form.holdings.length > 0 && (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ligne</th>
                  <th>Type</th>
                  <th style={{ width: 140 }}>Poids cible (%)</th>
                  <th style={{ width: 48 }} />
                </tr>
              </thead>
              <tbody>
                {form.holdings.map((h, i) => {
                  const sleeve =
                    h.kind === "sleeve"
                      ? existingPortfolios.find((p) => p.id === h.id)?.name ?? h.id
                      : h.id;
                  return (
                    <tr key={`${h.kind}:${h.id}`}>
                      <td>{sleeve}</td>
                      <td>{h.kind === "sleeve" ? "Poche interne" : "Fonds FDE"}</td>
                      <td>
                        <input
                          type="number"
                          min={0}
                          max={100}
                          step={0.5}
                          value={Number((h.weight * 100).toFixed(2))}
                          onChange={(e) => updateWeight(i, e.target.value)}
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn ghost"
                          onClick={() => removeHolding(i)}
                          aria-label="Retirer"
                        >
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          <div className="muted" style={{ fontSize: 12 }}>
            Total investi : <strong>{(totalWeight * 100).toFixed(2)} %</strong> — Cash résiduel :{" "}
            <strong>{(cashWeight * 100).toFixed(2)} %</strong>
          </div>
        </div>

        <label className="field">
          <span>Notes de gestion</span>
          <textarea
            rows={2}
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
            placeholder="Mandat, univers autorisé, règles d'arbitrage…"
          />
        </label>

        <div className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
          <button type="button" className="btn ghost" onClick={onCancel}>
            Annuler
          </button>
          <button type="submit" className="btn primary" disabled={submitting}>
            {submitting ? "Création et valorisation…" : "Créer la stratégie live"}
          </button>
        </div>
      </form>
    </Panel>
  );
}
