import type { ReactNode } from "react";

export function Panel({
  kicker,
  title,
  subtitle,
  actions,
  children,
}: {
  kicker?: string;
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="panel">
      {(kicker || title || subtitle || actions) && (
        <div className="panel-head">
          <div>
            {kicker && <span className="kicker">{kicker}</span>}
            {title && <h3>{title}</h3>}
            {subtitle && <p>{subtitle}</p>}
          </div>
          {actions && <div className="row">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
