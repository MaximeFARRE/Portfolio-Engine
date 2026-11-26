import type { components } from "./schema";
export type Experiment = components["schemas"]["Experiment"];
async function get<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`API : erreur ${response.status}`);
  return response.json() as Promise<T>;
}
export const listExperiments = () =>
  get<Experiment[]>("/api/v1/experiments?limit=100");
export const getExperiment = (id: string) =>
  get<Experiment>(`/api/v1/experiments/${encodeURIComponent(id)}?details=true`);
