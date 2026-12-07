import { useState } from "react";
import { Download } from "lucide-react";
import { getExperiment } from "../api/client";

export function DownloadExperiment({ id }: { id: string }) {
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);

  async function download() {
    setLoading(true);
    setError(false);
    try {
      const record = await getExperiment(id);
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(record, null, 2)], { type: "application/json" }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = `portfolio-engine-${id}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <span className="row">
      <button type="button" className="btn" onClick={() => void download()} disabled={loading}>
        <Download size={14} /> Télécharger les données JSON
      </button>
      {error && <span role="alert" className="helper">Téléchargement impossible.</span>}
    </span>
  );
}
