import { act, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { App } from "../../App";
import { META, mockApi, startSignedIn, user, type Call } from "../../test-utils";

const PAGES = [
  {
    path: "/accounting/profit-and-loss",
    name: "Profit and loss",
    words:
      "This report is coming soon. It will show revenue, expenses by category and the profit or loss for each month.",
  },
  {
    path: "/accounting/balance-sheet",
    name: "Balance sheet",
    words:
      "This report is coming soon. It will show what the business owns, what it owes and the owner's equity on a date you choose.",
  },
  {
    path: "/accounting/journal",
    name: "Journal",
    words:
      "This report is coming soon. It will list every journal entry with its date, accounts and amounts, and link to the invoice, payment or bill it came from.",
  },
  {
    path: "/accounting/aged-balances",
    name: "Aged balances",
    words:
      "This report is coming soon. It will show what customers owe and what the business owes suppliers, grouped by how late each amount is.",
  },
];

let calls: Call[];

beforeEach(() => {
  startSignedIn();
  calls = mockApi({
    "GET /me": { id: "alex", name: "Alex Rivera", email: "alex@accountable.example", initials: "AR" },
    "GET /meta": META,
  });
});

/** The router is made once for the app, so a test goes to an address as the Back button does. */
function visit(path: string) {
  act(() => {
    window.history.pushState({}, "", path);
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
}

function topBarLink() {
  const bar = within(screen.getByRole("navigation", { name: "Sections" }));
  return bar.getByRole("link", { name: "Accounting" });
}

describe("the Accounting section", () => {
  it.each(PAGES)("says what $name will show, under its heading and in the tab", async ({ path, name, words }) => {
    visit(path);
    render(<App />);

    expect((await screen.findByRole("heading", { level: 2 })).textContent).toBe(name);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Accounting");
    expect(screen.getByRole("main").querySelector("section p")!.textContent).toBe(words);
    await waitFor(() => expect(document.title).toBe(`${name} | Accountable`));
    // The pages read nothing but what the top bar needs.
    expect(calls.map((call) => call.path).filter((path) => path !== "/me" && path !== "/meta")).toEqual([]);
  });

  it.each(PAGES)(
    "links to its four pages in order, with $name and the top bar's link current",
    async ({ path, name }) => {
      visit(path);
      render(<App />);

      const links = within(await screen.findByRole("navigation", { name: "Accounting pages" })).getAllByRole("link");
      expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual(
        PAGES.map((page) => [page.name, page.path]),
      );
      expect(links.filter((link) => link.getAttribute("aria-current") === "page").map((l) => l.textContent)).toEqual([
        name,
      ]);
      expect(topBarLink().getAttribute("aria-current")).toBe("page");
    },
  );

  it("goes from the top bar on to Profit and loss, and Back leaves the section", async () => {
    visit("/settings");
    render(<App />);
    await screen.findByRole("navigation", { name: "Sections" });

    await user().click(topBarLink());
    expect((await screen.findByRole("heading", { level: 2 })).textContent).toBe("Profit and loss");
    expect(window.location.pathname).toBe("/accounting/profit-and-loss");

    act(() => window.history.back());
    await waitFor(() => expect(window.location.pathname).toBe("/settings"));
  });
});
