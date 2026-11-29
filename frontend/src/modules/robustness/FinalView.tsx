import { useState } from "react";
import { freezeProfiles, openFinal as openSavedFinal, type Experiment } from "../../api/client";
import { nonNull, toLine } from "../../ui/charts";
import { number, object } from "../../ui/data";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { confirmFinal, finalNotice } from "./model";

export function FinalView({
  record,
  onError,
  onOpened,
}: {
  record: Experiment;
  onError: (msg: string) => void;
  onOpened: (opened: Experiment, notice: string) => void;
}) {
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);

  const result = object(record.result);
  const config = object(record.config);
  const final = object(result.final_test);
  const profiles = Object.entries(object(final.profiles));
  const study = object(result.study);
  const completedTrials = (Array.isArray(study.trials) ? study.trials.map(object) : []).filter(
    (t) => t.status === "complete" && typeof t.id === "number",
  );
  const declaredProfiles = Object.keys(object(config.profiles));
  const [freezeRows, setFreezeRows] = useState<{ name: string; trialId: string }[]>(() =>
    declaredProfiles.length
      ? declaredProfiles.map((name) => ({
          name,
          trialId: String(object(study.selected_profiles)[name] ?? ""),
        }))
      : [{ name: "Profil 1", trialId: "" }],
  );

  const open = async () => {
    try {
      confirmFinal(record, confirmation);
      setBusy(true);
      const opened = await openSavedFinal(record.id);
      setConfirmation("");
      onOpened(opened, finalNotice(opened));
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erreur lors de l’ouverture");
    } finally {
      setBusy(false);
    }
  };

  const freeze = async () => {
    try {
      const selections: Record<string, number> = {};
      for (const row of freezeRows) {
        const name = row.name.trim();
        if (!name || row.trialId === "") throw new Error("Renseignez un nom et un essai pour chaque profil.");
        selections[name] = Number(row.trialId);
      }
      setBusy(true);
      const frozen = await freezeProfiles(record.id, selections);
      onOpened(frozen, "Profils figés. Vous pouvez maintenant ouvrir le test final.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erreur lors du figeage des profils");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel">
      <h2>Test final · accès explicite</h2>
      {result.final_test ? (
        <div className="stack">
          <p>Cette validation a consommé le test final. Résultat enregistré :</p>
          {profiles.length > 0 ? (
            <>
              {profiles.map(([name, value]) => {
                const profile = object(value);
                const metrics = object(profile.metrics);
                return (
                  <p key={name}>
                    <strong>{name}</strong> · CAGR : {number(metrics.cagr, true)} · Sharpe :{" "}
                    {number(metrics.sharpe)} · Drawdown : {number(metrics.max_drawdown, true)}{" "}
                    {Boolean(profile.error) && <span className="alert error">{String(profile.error)}</span>}
                  </p>
                );
              })}
              <TimeSeriesChart
                series={nonNull(profiles.map(([name, value], i) => toLine(`${name} · base 100`, object(value).base_100, i)))}
                height={320}
              />
            </>
          ) : (
            <>
              <p>
                CAGR : {number(object(final.metrics).cagr, true)} · Sharpe :{" "}
                {number(object(final.metrics).sharpe)} · Drawdown :{" "}
                {number(object(final.metrics).max_drawdown, true)}
              </p>
              {Boolean(final.error) && <p className="alert error">{String(final.error)}</p>}
              <TimeSeriesChart series={nonNull([toLine("Test final", final.base_100, 0)])} height={320} />
            </>
          )}
        </div>
      ) : (
        <div className="stack">
          <div className="alert warn">
            <strong>Action définitive pour ce protocole</strong>
            <p style={{ marginTop: 4 }}>
              L’ouverture vérifie les données de développement et évalue les candidats enregistrés. Le test est consommé
              avant sa lecture, même en cas d’échec ultérieur.
            </p>
            {Object.entries(object(result.selected_configs)).map(([name, cfg]) => (
              <p key={name} style={{ marginTop: 6 }}>
                {name} :{" "}
                {Object.entries(object(object(cfg).initial_weights))
                  .map(([asset, weight]) => `${asset} ${number(weight, true)}`)
                  .join(" · ")}
              </p>
            ))}
          </div>
          {Boolean(config.allocation) && completedTrials.length > 0 && (
            <details className="panel">
              <summary>
                Figer des profils d’allocation <span>Sélection manuelle d’essais terminés avant ouverture</span>
              </summary>
              <div className="stack" style={{ gap: 8 }}>
                {freezeRows.map((row, idx) => (
                  <div className="asset-row" key={idx}>
                    <input
                      aria-label={`Nom du profil ${idx + 1}`}
                      value={row.name}
                      disabled={declaredProfiles.length > 0}
                      onChange={(e) =>
                        setFreezeRows((prev) =>
                          prev.map((x, j) => (j === idx ? { ...x, name: e.target.value } : x)),
                        )
                      }
                    />
                    <select
                      aria-label={`Essai du profil ${idx + 1}`}
                      value={row.trialId}
                      onChange={(e) =>
                        setFreezeRows((prev) =>
                          prev.map((x, j) => (j === idx ? { ...x, trialId: e.target.value } : x)),
                        )
                      }
                    >
                      <option value="">Choisir un essai</option>
                      {completedTrials.map((t) => (
                        <option key={String(t.id)} value={String(t.id)}>
                          #{String(t.id)} · CAGR {number(object(t.validation).cagr, true)} · Vol{" "}
                          {number(object(t.validation).volatility, true)}
                        </option>
                      ))}
                    </select>
                    {!declaredProfiles.length && freezeRows.length > 1 && (
                      <button
                        type="button"
                        className="btn btn-ghost"
                        onClick={() => setFreezeRows((prev) => prev.filter((_, j) => j !== idx))}
                      >
                        Retirer
                      </button>
                    )}
                  </div>
                ))}
                <div className="row">
                  {!declaredProfiles.length && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() =>
                        setFreezeRows((prev) => [...prev, { name: `Profil ${prev.length + 1}`, trialId: "" }])
                      }
                    >
                      Ajouter un profil
                    </button>
                  )}
                  <button type="button" className="btn" disabled={busy} onClick={() => void freeze()}>
                    Figer ces profils
                  </button>
                </div>
              </div>
            </details>
          )}
          <label style={{ maxWidth: 320 }}>
            Pour confirmer, saisir OUVRIR
            <input
              value={confirmation}
              autoComplete="off"
              onChange={(e) => setConfirmation(e.target.value)}
            />
          </label>
          <div>
            <button
              type="button"
              className="btn primary"
              disabled={busy || confirmation !== "OUVRIR"}
              onClick={() => void open()}
            >
              Ouvrir et consommer le test final
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
