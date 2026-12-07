import type { ReactNode } from "react";

export type Column<T> = {
  key: string;
  header: ReactNode;
  render: (row: T, index: number) => ReactNode;
};

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  empty = "Aucune donnée disponible.",
  selectedKey,
  onRowClick,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string | number;
  empty?: string;
  selectedKey?: string | number | null;
  onRowClick?: (row: T) => void;
}) {
  if (!rows.length) return <p className="helper">{empty}</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key}>{col.header}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const key = rowKey(row, index);
            const selected = selectedKey !== undefined && selectedKey === key;
            return (
              <tr
                key={key}
                className={[selected ? "row-selected" : "", onRowClick ? "clickable" : ""].filter(Boolean).join(" ")}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
              >
                {columns.map((col) => (
                  <td key={col.key}>{col.render(row, index)}</td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
