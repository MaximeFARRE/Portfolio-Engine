#!/bin/bash
# Replay only the audited historical scripts. Never load the archived pickle files.
set -eu
src=${1:?directory containing the three original scripts}
out=${2:?new output directory}
mkdir "$out"
tmp=$(mktemp -d)
export SECTOR_OUT="$(cd "$out" && pwd)"
export PYTHONUNBUFFERED=1
(
 cd "$src"
 shasum -a 256 -c <<'HASH'
90cd6bcaf6ec8c1886261fbb2d3b04389c9d061976ae2dcc67ce3b9a61b2ee43  sector_capw_unbounded_study.py
9c9b6e028e0f3934536cf74371ddd4a32a2af6a775d5a43b174d7925ea346d09  sector_indicator_study.py
c24becde563e5eb5992e6571fde6e2c8097650704720a65fe58318582835d317  sector_study_v2_refinement.py
HASH
)
trap 'rm -f "$tmp/cap.py" "$tmp/ew.py" "$tmp/sector_indicator_study.py"; rmdir "$tmp"' EXIT
export PYTHONDONTWRITEBYTECODE=1
sed -n '1,536p' "$src/sector_indicator_study.py" > "$tmp/sector_indicator_study.py"
sed -n '1,28p;31,244p' "$src/sector_study_v2_refinement.py" > "$tmp/ew.py"
cat >> "$tmp/ew.py" <<'PY'
from sector_indicator_study import study_bundle
import os
out = Path(os.environ["SECTOR_OUT"])
for key, data in study_bundle.items():
    data["df_bt"].to_csv(out / f"{key}_ew1.csv", index=False)
    v2_results[key]["df_bt2"].to_csv(out / f"{key}_ew2.csv", index=False)
    data["sec_df"].to_csv(out / f"{key}_sectors.csv")
    print("counts", key, {n: a["n_months"] for n,a in data["acc_full"].items()})
    data["df_acc"].to_csv(out / f"{key}_accuracy.csv", index=False)
    pd.DataFrame.from_dict(v2_results[key]["acc_map"], orient="index").drop(
        columns=["ls_monthly", "sector_stats", "quintiles_ex_ann"]
    ).to_csv(out / f"{key}_refinement.csv")
PY
sed -n '1,523p' "$src/sector_capw_unbounded_study.py" | sed 's/"MSCI_USA", "MSCI_WORLD", "STOXX_EUROPE600"/"MSCI_USA", "STOXX_EUROPE600"/' > "$tmp/cap.py"
cat >> "$tmp/cap.py" <<'PY'
    import os
    out = Path(os.environ["SECTOR_OUT"])
    key = "US" if ccy == "USD" else "EU"
    df_res.to_csv(out / f"{key}_cap.csv", index=False)
    snap["raw_score"] = sc_c
    print("Quality", key, r2, te, "decisions", len(cap_w), "last quarterly", cap_w.index[::3][-1])
    import hashlib
    import ffn
    levels = mi.levels
    parent_id = "MSCI_USA_NET_USD" if key == "US" else "STOXX_EUROPE600_NET_EUR"
    raw_parent = ped.get(parent_id).dropna()
    observed = raw_parent.loc[levels.index[0]:levels.index[-1]].index
    dates = cap_w.loc[slice(*PERIODS["FULL"])].index
    series = bm_real_navs["FULL"].pct_change().dropna()
    print("Calendar", key, len(levels), len(levels.index.difference(observed)),
          len(observed.difference(levels.index)), len(dates)-1, len(dates)-3)
    print("Sortino", key, ffn.calc_sortino_ratio(series, rf=0., nperiods=252))
    for label, frame in {"prices": levels, "parent": parent_lvl, **scores}.items():
        print(key, label, hashlib.sha256(frame.to_csv().encode()).hexdigest())
    sept = cap_w.index[::3][-1]
    snap["sep_score"] = scores["C_Mom50_Macro50"].loc[sept]
    snap["sep_target_pct"] = (cap_w.loc[sept]*100 +
                              act_stats_map["C_MomMac_CutNeg_Unb_Q"].loc[sept])
    snap.to_csv(out / f"{key}_snapshot.csv")

    # Same macro ranking, decision dates, initial exposure and trading costs.
    comparisons = []
    start, end = PERIODS["FULL"]
    for freq, step in [("M", 1), ("Q", 3)]:
        schedules = {k: {} for k in ("EW10", "Bottom3", "Other7")}
        for dt, row in scores["S2_Macro_Clock"].iloc[::step].iterrows():
            ranked = row.sort_values(ascending=False).index
            for name, group in zip(schedules, (ranked, ranked[7:], ranked[:7])):
                schedules[name][str(dt.date())] = {
                    sid_map[k]: float(k in group)/len(group) for k in SECTORS_10
                }
        for name, schedule in schedules.items():
            first = schedule.pop(min(schedule))
            for fee in (0., .001):
                bt = run_backtest(first, start, end, currency=ccy, decisions=schedule,
                                  availability="assumed_next_session", fee_rate=fee,
                                  allow_index_proxy=True, calendar_policy="intersection", _inputs=mi)
                m = analyze(bt, risk_free=0., annualization=252).metrics
                comparisons.append([freq, name, fee*10000, 100*m["cagr"], 100*m["turnover_annualized"]])
    pd.DataFrame(comparisons, columns=["frequency","basket","fee_bp","cagr_pct","turnover_pct"]).to_csv(
        out / f"{key}_matched.csv", index=False)

PY
.venv/bin/python "$tmp/cap.py" > "$out/cap.log" &
pid=$!
.venv/bin/python "$tmp/ew.py" > "$out/ew.log"
wait "$pid"
