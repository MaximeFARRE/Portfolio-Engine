import { useCallback, useEffect, useState } from "react";
import { Pencil, X } from "lucide-react";
import {
  getLiveFundMetadata,
  getLivePortfolioComposition,
  putLiveFundMetadata,
  type LiveCompositionResponse,
  type LiveFundMetadataRequest,
} from "../../api/client";
import { KpiStrip } from "../../ui/KpiStrip";
import { Panel } from "../../ui/Panel";
import { fmtPct } from "./model";

type ViewMode = "lookthrough" | "direct";

type FundForm = {
  isin: string;
  asset_class: string;
  region: string;
  category: string;
  ter_bps: string;
  srri: string;
  manager: string;
  notes: string;
};

function BreakdownCard({
  title,
  slices,
}: {
  title: string;
  slices: { label: string; weight: number }[];
}) {
  if (!slices.length) return null;
  return (
    <Panel title={title}>
      <table className="data-table">
        <tbody>
          {slices.map((s) => (
            <tr key={s.label}>
              <td>{s.label}</td>
              <td className="num" style={{ width: 90 }}>
                {fmtPct(s.weight, 1, false)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

export function CompositionTab({ portfolioId }: { portfolioId: string }) {
  const [comp, setComp] = useState<LiveCompositionResponse | null>(null);
  const [mode, setMode] = useState<ViewMode>("lookthrough");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [editingFundId, setEditingFundId] = useState<string | null>(null);
  const [fundForm, setFundForm] = useState<FundForm>({
    isin: "",
    asset_class: "",
    region: "",
    category: "",
    ter_bps: "",
    srri: "",
    manager: "",
    notes: "",
  });
  const [savingFund, setSavingFund] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await getLivePortfolioComposition(portfolioId);
      setComp(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement de la composition");
    } finally {
      setLoading(false);
    }
  }, [portfolioId]);

  useEffect(() => {
    void load();
  }, [load]);

  const openFundEditor = async (seriesId: string) => {
    setEditingFundId(seriesId);
    setError("");
    try {
      const meta = await getLiveFundMetadata(seriesId);
      setFundForm({
        isin: meta.isin ?? "",
        asset_class: meta.asset_class ?? "",
        region: meta.region ?? "",
        category: meta.category ?? "",
        ter_bps: meta.ter_bps != null ? String(meta.ter_bps) : "",
        srri: meta.srri != null ? String(meta.srri) : "",
        manager: meta.manager ?? "",
        notes: meta.notes ?? "",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de charger la fiche fonds");
    }
  };

  const saveFund = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingFundId) return;
    setSavingFund(true);
    setError("");
    try {
      const payload: LiveFundMetadataRequest = {
        isin: fundForm.isin.trim() || null,
        asset_class: fundForm.asset_class.trim() || null,
        region: fundForm.region.trim() || null,
        category: fundForm.category.trim() || null,
        ter_bps: fundForm.ter_bps.trim() ? Number(fundForm.ter_bps) : null,
        srri: fundForm.srri.trim() ? Number(fundForm.srri) : null,
        manager: fundForm.manager.trim() || null,
        notes: fundForm.notes.trim() || null,
      };
      await putLiveFundMetadata(editingFundId, payload);
      setEditingFundId(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de l'enregistrement");
    } finally {
      setSavingFund(false);
    }
  };

  if (loading && !comp) {
    return <p className="muted">Calcul de la transparence et des ventilations…</p>;
  }
  if (!comp) {
    return error ? (
      <p role="alert" className="alert error">
        {error}
      </p>
    ) : null;
  }

  const ltHoldings = comp.lookthrough_holdings ?? [];
  const directPositions = comp.direct_positions ?? [];
  const contributions = comp.contributions ?? [];

  const kpis = [
    { label: "Fonds sous-jacents (Look-Through)", value: String(ltHoldings.length) },
    { label: "Lignes directes", value: String(directPositions.length) },
    { label: "Trésorerie agrégée", value: fmtPct(comp.lookthrough_cash_weight, 2, false) },
    {
      label: "TER moyen pondéré",
      value: comp.weighted_ter_bps != null ? `${comp.weighted_ter_bps.toFixed(1)} bps` : "—",
    },
  ];

  return (
    <div className="stack" style={{ gap: 16 }}>
      {error && (
        <p role="alert" className="alert error">
          {error}
        </p>
      )}

      <KpiStrip items={kpis} />

      {editingFundId && (
        <Panel
          title={`Fiche fonds locale — ${editingFundId}`}
          actions={
            <button type="button" className="btn ghost" onClick={() => setEditingFundId(null)}>
              <X size={14} /> Fermer
            </button>
          }
        >
          <form className="stack" onSubmit={saveFund} style={{ gap: 12 }}>
            <div className="form-grid">
              <label className="field">
                <span>ISIN</span>
                <input
                  value={fundForm.isin}
                  onChange={(e) => setFundForm({ ...fundForm, isin: e.target.value })}
                  placeholder="FR00… / LU0…"
                />
              </label>
              <label className="field">
                <span>Classe d&apos;actifs</span>
                <input
                  value={fundForm.asset_class}
                  onChange={(e) => setFundForm({ ...fundForm, asset_class: e.target.value })}
                  placeholder="Actions, Obligations, Monétaire, Or…"
                />
              </label>
              <label className="field">
                <span>Zone géographique</span>
                <input
                  value={fundForm.region}
                  onChange={(e) => setFundForm({ ...fundForm, region: e.target.value })}
                  placeholder="Monde, Europe, USA, Émergents…"
                />
              </label>
              <label className="field">
                <span>Catégorie</span>
                <input
                  value={fundForm.category}
                  onChange={(e) => setFundForm({ ...fundForm, category: e.target.value })}
                  placeholder="Actions Large Cap, High Yield…"
                />
              </label>
              <label className="field">
                <span>TER / Frais courants (bps)</span>
                <input
                  type="number"
                  min={0}
                  max={500}
                  step={1}
                  value={fundForm.ter_bps}
                  onChange={(e) => setFundForm({ ...fundForm, ter_bps: e.target.value })}
                />
              </label>
              <label className="field">
                <span>SRRI (1-7)</span>
                <input
                  type="number"
                  min={1}
                  max={7}
                  step={1}
                  value={fundForm.srri}
                  onChange={(e) => setFundForm({ ...fundForm, srri: e.target.value })}
                />
              </label>
              <label className="field">
                <span>Société de gestion</span>
                <input
                  value={fundForm.manager}
                  onChange={(e) => setFundForm({ ...fundForm, manager: e.target.value })}
                />
              </label>
              <label className="field">
                <span>Notes</span>
                <input
                  value={fundForm.notes}
                  onChange={(e) => setFundForm({ ...fundForm, notes: e.target.value })}
                />
              </label>
            </div>
            <div className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="btn ghost" onClick={() => setEditingFundId(null)}>
                Annuler
              </button>
              <button type="submit" className="btn primary" disabled={savingFund}>
                {savingFund ? "Enregistrement…" : "Enregistrer la fiche"}
              </button>
            </div>
          </form>
        </Panel>
      )}

      <Panel
        title={
          mode === "lookthrough"
            ? `Vue Transparence — Fonds finaux (${comp.as_of ?? "—"})`
            : `Vue Directe — Poches & fonds (${comp.as_of ?? "—"})`
        }
        actions={
          <div className="row" style={{ gap: 6 }}>
            <button
              type="button"
              className={`btn ${mode === "lookthrough" ? "primary" : "ghost"}`}
              onClick={() => setMode("lookthrough")}
            >
              Transparence (Look-Through)
            </button>
            <button
              type="button"
              className={`btn ${mode === "direct" ? "primary" : "ghost"}`}
              onClick={() => setMode("direct")}
            >
              Vue Poches / Directe
            </button>
          </div>
        }
      >
        {mode === "lookthrough" ? (
          <table className="data-table">
            <thead>
              <tr>
                <th>Fonds</th>
                <th>Origine (Poches)</th>
                <th>Classe / Zone</th>
                <th className="num">TER</th>
                <th className="num">Poids agrégé</th>
                <th style={{ width: 90 }} />
              </tr>
            </thead>
            <tbody>
              {ltHoldings.map((h) => (
                <tr key={h.series_id}>
                  <td>
                    <strong>{h.label}</strong>
                    <div className="muted" style={{ fontSize: 11 }}>
                      {h.series_id}
                      {h.isin ? ` · ${h.isin}` : ""}
                      {h.currency ? ` · ${h.currency}` : ""}
                    </div>
                  </td>
                  <td>{(h.sources ?? []).join(", ")}</td>
                  <td>
                    {h.asset_class ?? "—"}
                    {h.region ? ` · ${h.region}` : ""}
                  </td>
                  <td className="num">{h.ter_bps != null ? `${h.ter_bps.toFixed(0)} bps` : "—"}</td>
                  <td className="num">{fmtPct(h.weight, 2, false)}</td>
                  <td>
                    <button
                      type="button"
                      className="btn ghost"
                      onClick={() => void openFundEditor(h.series_id)}
                    >
                      <Pencil size={13} /> Fiche
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Ligne</th>
                <th>Type</th>
                <th className="num">Poids réel</th>
                <th className="num">Cible</th>
                <th className="num">Drift</th>
                <th>Date cours</th>
              </tr>
            </thead>
            <tbody>
              {directPositions.map((p) => (
                <tr key={`${p.kind}:${p.id}`}>
                  <td>
                    <strong>{p.label}</strong>
                    <div className="muted" style={{ fontSize: 11 }}>
                      {p.id}
                    </div>
                  </td>
                  <td>{p.kind === "sleeve" ? "Poche interne" : "Fonds FDE"}</td>
                  <td className="num">{fmtPct(p.weight, 2, false)}</td>
                  <td className="num">{fmtPct(p.target_weight, 2, false)}</td>
                  <td className="num">{fmtPct(p.drift, 2, true)}</td>
                  <td>
                    {p.price_date}
                    {p.staleness_days > 0 && <span className="muted"> (J-{p.staleness_days})</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>

      <div className="form-grid">
        <BreakdownCard title="Par classe d'actifs" slices={comp.by_asset_class ?? []} />
        <BreakdownCard title="Par zone géographique" slices={comp.by_region ?? []} />
        <BreakdownCard title="Par devise" slices={comp.by_currency ?? []} />
        <BreakdownCard title="Par catégorie" slices={comp.by_category ?? []} />
      </div>

      {contributions.length > 0 && (
        <Panel title="Contributions à la performance (lignes directes depuis le lancement)">
          <table className="data-table">
            <thead>
              <tr>
                <th>Ligne</th>
                <th>Type</th>
                <th className="num">Poids actuel</th>
                <th className="num">Perf ligne</th>
                <th className="num">Contribution approx.</th>
              </tr>
            </thead>
            <tbody>
              {contributions.map((c) => (
                <tr key={`${c.kind}:${c.id}`}>
                  <td>{c.label}</td>
                  <td>{c.kind === "sleeve" ? "Poche" : "Fonds"}</td>
                  <td className="num">{fmtPct(c.weight, 2, false)}</td>
                  <td className="num">{fmtPct(c.return_pct)}</td>
                  <td className="num">{fmtPct(c.contribution)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </div>
  );
}
