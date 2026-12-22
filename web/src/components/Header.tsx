import { formatTerm } from "../lib/calendar";

export function Header({ term, demo }: { term: string | null; demo: boolean }) {
  return (
    <header className="app-header">
      <div className="brand">
        <div className="brand-mark" aria-hidden="true">CP</div>
        <span className="brand-name">ClassPath</span>
        <span className="brand-badge">Hunter College</span>
        {demo && <span className="brand-badge demo" title="Using sample data, not the live API">Demo data</span>}
      </div>
      <div className="header-term">{term ? formatTerm(term) : "CUNY Schedule Builder"}</div>
    </header>
  );
}
