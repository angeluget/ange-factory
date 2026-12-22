import type { ReactNode } from "react";

/** tabTitle names the browser's tab when it differs from the heading. */
type Props = { title: string; tabTitle?: string; baseline?: boolean; children?: ReactNode };

export function PageHeader({ title, tabTitle = title, baseline, children }: Props) {
  return (
    <div className={`flex flex-none gap-[18px] px-6 pt-3 pb-2.5 ${baseline ? "items-baseline" : "items-center"}`}>
      <title>{`${tabTitle} | Accountable`}</title>
      <h1 className="min-w-0 truncate">{title}</h1>
      {children}
    </div>
  );
}
