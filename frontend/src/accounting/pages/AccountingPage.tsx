import { NavLink } from "react-router";

import { PageHeader } from "../../components/PageHeader";

/** The section's pages, in the order their links show (J12). */
const PAGES = [
  { to: "/accounting/profit-and-loss", label: "Profit and loss" },
  { to: "/accounting/balance-sheet", label: "Balance sheet" },
  { to: "/accounting/journal", label: "Journal" },
  { to: "/accounting/aged-balances", label: "Aged balances" },
];

function PageLinks() {
  return (
    <nav aria-label="Accounting pages" className="flex gap-1">
      {PAGES.map(({ to, label }) => (
        <NavLink
          key={to}
          to={to}
          className={({ isActive }) =>
            `flex h-8 items-center rounded-control px-3 font-medium ${
              isActive ? "bg-panel font-semibold" : "hover:bg-panel"
            }`
          }
        >
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

/** One Accounting page until its report arrives: what it will show, under the section's links. */
export function AccountingPage({ name, coming }: { name: string; coming: string }) {
  return (
    <>
      <PageHeader title="Accounting" tabTitle={name}>
        <PageLinks />
      </PageHeader>
      <div className="px-5 pb-4">
        <section className="panel flex flex-col items-center gap-2 px-6 py-12 text-center">
          <h2>{name}</h2>
          <p className="text-muted">This report is coming soon. {coming}</p>
        </section>
      </div>
    </>
  );
}
