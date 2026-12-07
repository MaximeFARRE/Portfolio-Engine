export type KpiItem = {
  label: string;
  value: string;
};

export function KpiStrip({ items }: { items: KpiItem[] }) {
  if (!items.length) return null;
  return (
    <div className="kpi-strip">
      {items.map((item) => (
        <div className="kpi-card" key={item.label}>
          <span>{item.label}</span>
          <strong>{item.value}</strong>
        </div>
      ))}
    </div>
  );
}
