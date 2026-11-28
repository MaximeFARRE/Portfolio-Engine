import { useEffect, useRef } from "react";
import Plotly from "plotly.js-cartesian-dist-min";
import type { Data, Layout } from "plotly.js";
export default function Chart({
  data,
  percent = false,
  height = 250,
  log = false,
  heatmap = false,
  xPercent = false,
  xCategory = false,
}: {
  data: Partial<Data>[];
  percent?: boolean;
  height?: number;
  log?: boolean;
  heatmap?: boolean;
  xPercent?: boolean;
  xCategory?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const layout: Partial<Layout> = {
      height,
      margin: { l: 55, r: 20, t: 15, b: 35 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: "#829098", family: "Inter, sans-serif", size: 11 },
      xaxis: {
        gridcolor: "#202c30",
        zeroline: false,
        tickformat: xPercent ? ".1%" : undefined,
        type: heatmap || xCategory ? "category" : undefined,
      },
      yaxis: {
        gridcolor: "#202c30",
        zeroline: false,
        tickformat: percent ? ".0%" : undefined,
        type: heatmap ? "category" : log ? "log" : undefined,
      },
      showlegend: data.length > 1,
      legend: { orientation: "h", y: 1.12, font: { color: "#bdc9c8" } },
      hovermode: heatmap ? "closest" : "x unified",
    };
    void Plotly.react(node, data as Data[], layout, {
      responsive: true,
      displaylogo: false,
      displayModeBar: false,
    });
    return () => {
      Plotly.purge(node);
    };
  }, [data, height, percent, log, heatmap, xPercent, xCategory]);
  const names = data.map((trace) => trace.name).filter(Boolean).join(", ");
  return <div ref={ref} className="chart" role="img" aria-label={names ? `Graphique : ${names}` : "Graphique des données affichées"} />;
}
