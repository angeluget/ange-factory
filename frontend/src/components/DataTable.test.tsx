import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MemoryRouter, useLocation, useSearchParams } from "react-router";

import { ApiError } from "../lib/api";
import { plural } from "../lib/words";
import { user } from "../test-utils";
import { DataTable, type FilterNote, type HiddenRows, type RowAction, type TableColumn } from "./DataTable";

type Row = { id: number; name: string; city: string | null; stage: string; amount: number | null };

const STAGE_ORDER = ["new", "qualified", "won"];

const COLUMNS: TableColumn<Row>[] = [
  { id: "name", header: "Name", value: (row) => row.name, searchable: true },
  { id: "city", header: "City", value: (row) => row.city, searchable: true },
  {
    id: "stage",
    header: "Stage",
    value: (row) => row.stage,
    searchable: true,
    sortValue: (row) => STAGE_ORDER.indexOf(row.stage),
  },
  { id: "amount", header: "Amount", value: (row) => row.amount, numeric: true },
];

const ROWS: Row[] = [
  { id: 1, name: "Bravo", city: "Oslo", stage: "won", amount: 30 },
  { id: 2, name: "alpha", city: null, stage: "new", amount: 10 },
  { id: 3, name: "Charlie", city: "Lima", stage: "qualified", amount: null },
];

function many(count: number): Row[] {
  return Array.from({ length: count }, (_, index) => ({
    id: index + 1,
    name: `Row ${String(index + 1).padStart(3, "0")}`,
    city: index === 74 ? "Quito" : "Oslo",
    stage: "new",
    amount: index,
  }));
}

function Address() {
  const location = useLocation();
  return <output data-testid="address">{location.search}</output>;
}

function show(rows: Row[] | undefined, address = "/", extra = {}) {
  const handlers = { onAdd: vi.fn(), onEdit: vi.fn(), onDelete: vi.fn() };
  render(
    <MemoryRouter initialEntries={[address]}>
      <DataTable
        noun="thing"
        rows={rows}
        columns={COLUMNS}
        defaultSort={{ id: "name", desc: false }}
        rowId={(row) => row.id}
        rowName={(row) => row.name}
        rowHref={(row) => `/things/${row.id}`}
        {...handlers}
        {...extra}
      />
      <Address />
    </MemoryRouter>,
  );
  return handlers;
}

/** Read straight from the table, because a role query reads every element, which is slow on 50 rows. */
function names() {
  return [...document.querySelectorAll("tbody tr")].map((row) => row.querySelector("td")!.textContent);
}

function address() {
  return screen.getByTestId("address").textContent;
}

async function sortBy(header: string) {
  const headings = within(document.querySelector("thead")!);
  await user().click(headings.getByRole("button", { name: header }));
}

describe("search", () => {
  it("ignores case", async () => {
    show(ROWS);
    await user().type(screen.getByRole("searchbox"), "BRAV");
    expect(names()).toEqual(["Bravo"]);
  });

  it("matches any text column", async () => {
    show(ROWS);
    await user().type(screen.getByRole("searchbox"), "lima");
    expect(names()).toEqual(["Charlie"]);
  });

  it("leaves out columns that aren't text", async () => {
    show(ROWS, "/?q=30");
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("covers every row, not just the current page", () => {
    show(many(120));
    fireEvent.change(screen.getByLabelText("Search things"), { target: { value: "quito" } });
    expect(names()).toEqual(["Row 075"]);
  });

  it("says when nothing matches and offers to clear it", async () => {
    show(ROWS, "/?q=zzz");
    expect(screen.getByText("No things match.")).toBeTruthy();
    await user().click(screen.getByRole("button", { name: "Clear search" }));
    expect(names()).toHaveLength(3);
    expect(address()).toBe("");
  });
});

describe("sort", () => {
  it("starts on the default sort, ignoring case", () => {
    show(ROWS);
    expect(names()).toEqual(["alpha", "Bravo", "Charlie"]);
  });

  it("goes ascending, then descending, and a third click doesn't clear it", async () => {
    show(ROWS);
    await sortBy("Amount");
    expect(names()).toEqual(["alpha", "Bravo", "Charlie"]);
    await sortBy("Amount");
    expect(names()).toEqual(["Bravo", "alpha", "Charlie"]);
    await sortBy("Amount");
    expect(names()).toEqual(["alpha", "Bravo", "Charlie"]);
    expect(address()).toContain("dir=asc");
  });

  it("counts two clicks that land before the table has redrawn", () => {
    show(ROWS);
    const heading = screen.getByRole("button", { name: "Amount" });
    act(() => {
      heading.click();
      heading.click();
    });
    expect(address()).toContain("dir=desc");
    expect(names()).toEqual(["Bravo", "alpha", "Charlie"]);
  });

  it("puts blanks last both ways", async () => {
    show(ROWS);
    await sortBy("City");
    expect(names()).toEqual(["Charlie", "Bravo", "alpha"]);
    await sortBy("City");
    expect(names()).toEqual(["Bravo", "Charlie", "alpha"]);
  });

  it("uses a column's own order", async () => {
    show(ROWS);
    await sortBy("Stage");
    expect(names()).toEqual(["alpha", "Charlie", "Bravo"]);
    await sortBy("Stage");
    expect(names()).toEqual(["Bravo", "Charlie", "alpha"]);
  });

  it("marks the sorted heading", async () => {
    show(ROWS);
    expect(screen.getByRole("columnheader", { name: /Name/ }).getAttribute("aria-sort")).toBe("ascending");
  });

  it("covers every row, not just the current page", async () => {
    show(many(120));
    await sortBy("Name");
    expect(names()[0]).toBe("Row 120");
  });
});

describe("paging", () => {
  it("shows 50 rows a page", () => {
    show(many(120));
    expect(names()).toHaveLength(50);
    expect(screen.getByText("1-50 of 120")).toBeTruthy();
  });

  it("moves between pages", async () => {
    show(many(120));
    await user().click(screen.getByText("Next", { selector: "button" }));
    expect(names()[0]).toBe("Row 051");
    expect(address()).toBe("?page=2");
    await user().click(screen.getByText("Previous", { selector: "button" }));
    expect(names()[0]).toBe("Row 001");
    expect(address()).toBe("");
  });

  it("shows no paging controls for a single page", () => {
    show(many(50));
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
  });

  it("stops at the last page", () => {
    show(many(120), "/?page=3");
    expect(names()).toHaveLength(20);
    expect((screen.getByRole("button", { name: "Next" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("an address past the end", () => {
  function table(rows: Row[] | undefined, start: string) {
    const element = (current: Row[] | undefined) => (
      <MemoryRouter initialEntries={[start]}>
        <DataTable
          noun="thing"
          rows={current}
          columns={COLUMNS}
          defaultSort={{ id: "name", desc: false }}
          rowId={(row) => row.id}
          rowName={(row) => row.name}
          rowHref={(row) => `/things/${row.id}`}
          onAdd={vi.fn()}
          onEdit={vi.fn()}
          onDelete={vi.fn()}
        />
        <Address />
      </MemoryRouter>
    );
    const view = render(element(rows));
    return { update: (next: Row[] | undefined) => view.rerender(element(next)) };
  }

  it("goes back a page when the only row on the last page is deleted", async () => {
    const { update } = table(many(51), "/?page=2");
    expect(names()).toEqual(["Row 051"]);
    update(many(50));
    await waitFor(() => expect(names()).toHaveLength(50));
    expect(address()).toBe("");
  });

  it("goes to the new last page when more than one page remains", async () => {
    const { update } = table(many(101), "/?page=3");
    update(many(100));
    await waitFor(() => expect(names()[0]).toBe("Row 051"));
    expect(address()).toBe("?page=2");
    expect(screen.getByText("51-100 of 100")).toBeTruthy();
  });

  it("goes to the last page for an old link", async () => {
    show(many(75), "/?page=9");
    await waitFor(() => expect(names()[0]).toBe("Row 051"));
    expect(address()).toBe("?page=2");
  });

  it("counts only the rows a search leaves", async () => {
    show(many(120), "/?q=quito&page=3");
    await waitFor(() => expect(names()).toEqual(["Row 075"]));
    expect(address()).toBe("?q=quito");
  });

  it("keeps other settings when it moves", async () => {
    show(many(75), "/?page=9&status=lead&sort=amount&dir=desc");
    await waitFor(() => expect(address()).toBe("?page=2&status=lead&sort=amount&dir=desc"));
  });

  it("invites the first record once every row is gone", async () => {
    const { update } = table(many(51), "/?page=2");
    update([]);
    expect(await screen.findByText("No things yet. Add the first one.")).toBeTruthy();
    await waitFor(() => expect(address()).toBe(""));
  });

  it("keeps the page while the rows are still loading, so coming back still works", async () => {
    const { update } = table(undefined, "/?page=2");
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(address()).toBe("?page=2");
    update(many(75));
    await waitFor(() => expect(names()[0]).toBe("Row 051"));
    expect(address()).toBe("?page=2");
  });
});

describe("an address that makes no sense", () => {
  it.each(["abc", "0", "-1", ""])("reads page %j as the first page", (page) => {
    show(many(75), `/?page=${page}`);
    expect(names()[0]).toBe("Row 001");
  });

  it("ignores a sort on a column that doesn't exist", () => {
    show(ROWS, "/?sort=nothing&dir=desc");
    expect(names()).toEqual(["alpha", "Bravo", "Charlie"]);
  });

  it("reads an unknown direction as ascending", () => {
    show(ROWS, "/?sort=name&dir=sideways");
    expect(names()).toEqual(["alpha", "Bravo", "Charlie"]);
  });
});

describe("a failed read", () => {
  it("says so and offers to try again", async () => {
    const onRetry = vi.fn();
    show(undefined, "/", { error: new ApiError("server", "Something went wrong."), onRetry });
    expect(screen.getByRole("alert").textContent).toContain("Couldn't load this.");
    await user().click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("doesn't invite a first record, as if the table were empty", () => {
    show(undefined, "/", { error: new ApiError("server", "Something went wrong.") });
    expect(screen.queryByText("No things yet. Add the first one.")).toBeNull();
  });

  it("leaves a lost connection to the message across the top", () => {
    show(undefined, "/", { error: new ApiError("connection", "Can't reach Accountable.") });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the rows it has when a later read fails, and says so", async () => {
    const onRetry = vi.fn();
    show(ROWS, "/", { error: new ApiError("server", "Something went wrong."), onRetry });
    expect(names()).toHaveLength(3);
    expect(screen.getByRole("alert").textContent).toContain("Couldn't refresh this, so it may be out of date.");
    await user().click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("leaves a lost connection to the message across the top when it has rows too", () => {
    show(ROWS, "/", { error: new ApiError("connection", "Can't reach Accountable.") });
    expect(names()).toHaveLength(3);
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("the address", () => {
  it("restores search, sort and page", () => {
    show(many(120), "/?sort=amount&dir=desc&page=2&q=Row");
    expect(names()[0]).toBe("Row 070");
  });

  it("gets the search, and going back to page one", async () => {
    show(many(120), "/?page=2");
    await user().type(screen.getByRole("searchbox"), "x");
    expect(address()).toBe("?q=x");
  });

  it("gets the sort, and going back to page one", async () => {
    show(many(120), "/?page=2");
    await sortBy("Amount");
    expect(address()).toBe("?sort=amount&dir=asc");
  });

  it("keeps other settings, such as a status filter", async () => {
    show(ROWS, "/?status=lead");
    await sortBy("City");
    expect(address()).toContain("status=lead");
  });
});

describe("changes that land before the table has redrawn", () => {
  it("keeps a sort when the search changes straight after it", () => {
    show(ROWS);
    act(() => {
      screen.getByRole("button", { name: "Amount" }).click();
      fireEvent.change(screen.getByRole("searchbox"), { target: { value: "a" } });
    });
    expect(address()).toContain("sort=amount");
    expect(address()).toContain("q=a");
  });

  it("keeps a descending sort when the search changes straight after it", () => {
    show(ROWS);
    const heading = screen.getByRole("button", { name: "Amount" });
    act(() => {
      heading.click();
      heading.click();
      fireEvent.change(screen.getByRole("searchbox"), { target: { value: "a" } });
    });
    expect(address()).toContain("dir=desc");
    expect(address()).toContain("q=a");
  });

  it("counts two clicks on Next", () => {
    show(many(120));
    const next = screen.getByRole("button", { name: "Next" });
    act(() => {
      next.click();
      next.click();
    });
    expect(address()).toBe("?page=3");
  });

  it("keeps a search when the page changes straight after it", () => {
    show(many(120));
    act(() => {
      fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Row" } });
      screen.getByRole("button", { name: "Next" }).click();
    });
    expect(address()).toContain("q=Row");
    expect(address()).toContain("page=2");
  });
});

describe("empty and loading", () => {
  it("invites the first record", async () => {
    const { onAdd } = show([]);
    expect(screen.getByText("No things yet. Add the first one.")).toBeTruthy();
    await user().click(screen.getByRole("button", { name: "Add thing" }));
    expect(onAdd).toHaveBeenCalled();
  });

  it("doesn't invite a first record while loading", () => {
    show(undefined);
    expect(screen.queryByText("No things yet. Add the first one.")).toBeNull();
  });

  it("offers to clear a filter that leaves nothing", () => {
    show([], "/?status=lead", { filtered: true, clearParams: ["status"] });
    expect(screen.getByRole("button", { name: "Clear search" })).toBeTruthy();
  });
});

describe("rows", () => {
  it("has Edit and Delete on every row, naming the record", async () => {
    const { onEdit, onDelete } = show(ROWS);
    await user().click(screen.getByRole("button", { name: "Edit Bravo" }));
    expect(onEdit).toHaveBeenCalledWith(ROWS[0]);
    await user().click(screen.getByRole("button", { name: "Delete alpha" }));
    expect(onDelete).toHaveBeenCalledWith(ROWS[1]);
  });

  it("links each row to its record", () => {
    show(ROWS);
    expect(screen.getByRole("link", { name: "Bravo" }).getAttribute("href")).toBe("/things/1");
  });
});

/** A table whose rows only open their page, as Quotes' do (Q33). */
function showWithoutButtons(rows: Row[] | undefined, address = "/", extra = {}) {
  const onAdd = vi.fn();
  render(
    <MemoryRouter initialEntries={[address]}>
      <DataTable
        noun="thing"
        rows={rows}
        columns={COLUMNS}
        defaultSort={{ id: "name", desc: false }}
        rowId={(row) => row.id}
        rowName={(row) => row.name}
        rowHref={(row) => `/things/${row.id}`}
        onAdd={onAdd}
        {...extra}
      />
      <Address />
    </MemoryRouter>,
  );
  return onAdd;
}

describe("rows with no buttons", () => {
  it("have no Edit, Delete or column for them, and still open their page", () => {
    showWithoutButtons(ROWS);
    expect(screen.queryByRole("button", { name: /^(Edit|Delete) / })).toBeNull();
    expect(screen.getAllByRole("columnheader").map((header) => header.textContent)).toEqual([
      "Name",
      "City",
      "Stage",
      "Amount",
    ]);
    expect(screen.getByRole("link", { name: "Bravo" }).getAttribute("href")).toBe("/things/1");
  });
});

describe("a table's own words for no rows", () => {
  const EMPTY = {
    none: "No things yet. Add the first one from a deal.",
    add: "New thing",
    filtered: { message: "No lost things.", showAll: "Show all things" },
  };

  it("invite the first record in them", async () => {
    const onAdd = showWithoutButtons([], "/", { empty: EMPTY });
    expect(screen.getByText("No things yet. Add the first one from a deal.")).toBeTruthy();
    await user().click(screen.getByRole("button", { name: "New thing" }));
    expect(onAdd).toHaveBeenCalled();
  });

  it("say a filter left nothing, with a button that shows them all", async () => {
    showWithoutButtons([], "/?status=lost", { filtered: true, clearParams: ["status"], empty: EMPTY });
    expect(screen.getByText("No lost things.")).toBeTruthy();
    await user().click(screen.getByRole("button", { name: "Show all things" }));
    expect(address()).toBe("");
  });

  it("leave a search that matches nothing to say so as usual", () => {
    showWithoutButtons(ROWS, "/?status=lost&q=zzz", { filtered: true, clearParams: ["status"], empty: EMPTY });
    expect(screen.getByText("No things match.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Clear search" })).toBeTruthy();
  });
});

// Lost things stay out of the table until Show lost is ticked, as archived products do.
const LOST: HiddenRows<Row> = {
  which: (row) => row.stage === "lost",
  param: "lost",
  label: "Show lost",
  allHidden: "Every thing is lost.",
  hiddenMatch: (count) => `${count} lost things match.`,
};

const SOME_LOST: Row[] = [
  { id: 1, name: "Delta", city: "Oslo", stage: "lost", amount: 40 },
  { id: 2, name: "Alpha", city: "Lima", stage: "new", amount: 10 },
  { id: 3, name: "Charlie", city: "Quito", stage: "won", amount: 30 },
  { id: 4, name: "Bravo", city: "Oslo", stage: "lost", amount: 20 },
];

let archived: number[] = [];

function archiving(row: Row): RowAction {
  return { label: "Archive", icon: <span aria-hidden="true" />, onClick: () => archived.push(row.id) };
}

/** A table with Archive in place of Delete and lost things hidden. update() gives it new rows. */
function showHiding(rows: Row[], address = "/") {
  archived = [];
  const element = (current: Row[]) => (
    <MemoryRouter initialEntries={[address]}>
      <DataTable
        noun="thing"
        rows={current}
        columns={COLUMNS}
        defaultSort={{ id: "name", desc: false }}
        rowId={(row) => row.id}
        rowName={(row) => row.name}
        rowHref={(row) => `/things/${row.id}`}
        onAdd={vi.fn()}
        onEdit={vi.fn()}
        rowAction={archiving}
        hidden={LOST}
      />
      <Address />
    </MemoryRouter>
  );
  const view = render(element(rows));
  return { update: (next: Row[]) => view.rerender(element(next)) };
}

function showLost() {
  return screen.getByRole<HTMLInputElement>("checkbox", { name: /^Show lost/ });
}

describe("a second button in place of Delete", () => {
  it("takes Delete's place, named with the row, and doesn't open the row", async () => {
    showHiding(SOME_LOST);
    expect(screen.queryByRole("button", { name: /^Delete/ })).toBeNull();
    await user().click(screen.getByRole("button", { name: "Archive Charlie" }));
    expect(archived).toEqual([3]);
    expect(address()).toBe("");
  });
});

describe("rows hidden until a box shows them", () => {
  it("stay out of the table, with their count beside the box", () => {
    showHiding(SOME_LOST);
    expect(names()).toEqual(["Alpha", "Charlie"]);
    expect(showLost().checked).toBe(false);
    expect(showLost().parentElement?.textContent).toBe("Show lost (2)");
  });

  it("sort among the rest once the box is ticked, which the address keeps", async () => {
    showHiding(SOME_LOST, "/?page=1&sort=amount&dir=desc");
    await user().click(showLost());
    expect(names()).toEqual(["Delta", "Charlie", "Bravo", "Alpha"]);
    expect(address()).toBe("?sort=amount&dir=desc&lost=1");

    await user().click(showLost());
    expect(names()).toEqual(["Charlie", "Alpha"]);
    expect(address()).toBe("?sort=amount&dir=desc");
  });

  it("show from the start when the address says so", () => {
    showHiding(SOME_LOST, "/?lost=1");
    expect(showLost().checked).toBe(true);
    expect(names()).toEqual(["Alpha", "Bravo", "Charlie", "Delta"]);
  });

  it("say so when they're every row, with a button that shows them", async () => {
    showHiding(SOME_LOST.filter((row) => row.stage === "lost"));
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("Every thing is lost.")).toBeTruthy();
    expect(screen.queryByText("No things yet. Add the first one.")).toBeNull();
    await user().click(screen.getByRole("button", { name: "Show lost things" }));
    expect(names()).toEqual(["Bravo", "Delta"]);
    expect(address()).toBe("?lost=1");
  });

  it("still invite the first row when there are none at all", () => {
    showHiding([]);
    expect(screen.getByText("No things yet. Add the first one.")).toBeTruthy();
    expect(showLost().parentElement?.textContent).toBe("Show lost (0)");
  });

  it("are counted when only they match a search, with the same button", async () => {
    showHiding(SOME_LOST, "/?q=oslo");
    expect(screen.getByText("No things match. 2 lost things match.")).toBeTruthy();
    await user().click(screen.getByRole("button", { name: "Show lost things" }));
    expect(names()).toEqual(["Bravo", "Delta"]);
    expect(address()).toBe("?q=oslo&lost=1");
  });

  it("aren't mentioned when no row matches at all", () => {
    showHiding(SOME_LOST, "/?q=zzz");
    expect(screen.getByText("No things match.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Show lost things" })).toBeNull();
  });

  it("are counted only in the columns the search looks in", () => {
    showHiding(SOME_LOST, "/?q=40");
    expect(screen.getByText("No things match.")).toBeTruthy();
  });

  it("stay as they were when the search is cleared", async () => {
    showHiding(SOME_LOST, "/?q=zzz&lost=1");
    await user().click(screen.getByRole("button", { name: "Clear search" }));
    expect(address()).toBe("?lost=1");
    expect(names()).toEqual(["Alpha", "Bravo", "Charlie", "Delta"]);
  });
});

describe("a row that leaves the table", () => {
  it("moves focus to the search box if it had it", async () => {
    const { update } = showHiding(SOME_LOST);
    await user().click(screen.getByRole("button", { name: "Archive Charlie" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Archive Charlie" }));

    update(SOME_LOST.map((row) => (row.id === 3 ? { ...row, stage: "lost" } : row)));
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("searchbox")));
    expect(names()).toEqual(["Alpha"]);
  });

  it("leaves focus where it is if it didn't have it", async () => {
    const { update } = showHiding(SOME_LOST);
    await user().click(screen.getByRole("button", { name: "Edit Alpha" }));

    update(SOME_LOST.map((row) => (row.id === 3 ? { ...row, stage: "lost" } : row)));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Edit Alpha" }));
  });
});

describe("a hidden column, such as an invoice's Bill to", () => {
  const WITH_NOTE: TableColumn<Row>[] = [
    ...COLUMNS,
    { id: "note", header: "Note", value: () => "kept out of sight", searchable: true, hidden: true },
  ];

  it("is searched without being shown", async () => {
    showWithoutButtons(ROWS, "/", { columns: WITH_NOTE });
    expect(screen.queryByText("kept out of sight")).toBeNull();
    expect(screen.getAllByRole("columnheader")).toHaveLength(4);
    await user().type(screen.getByRole("searchbox"), "out of sight");
    await waitFor(() => expect(names()).toHaveLength(3));
    await user().type(screen.getByRole("searchbox"), " nowhere");
    expect(await screen.findByText("No things match.")).toBeTruthy();
  });
});

describe("a row's own button and Delete together", () => {
  it("come after Edit, in that order, each named with the row", async () => {
    archived = [];
    const { onDelete } = show(ROWS, "/", { rowAction: archiving });
    const row = screen.getByRole("link", { name: "Bravo" }).closest("tr")!;
    expect(
      within(row)
        .getAllByRole("button")
        .map((button) => button.getAttribute("aria-label")),
    ).toEqual(["Edit Bravo", "Archive Bravo", "Delete Bravo"]);
    await user().click(screen.getByRole("button", { name: "Archive Charlie" }));
    expect(archived).toEqual([3]);
    await user().click(screen.getByRole("button", { name: "Delete alpha" }));
    expect(onDelete).toHaveBeenCalledWith(ROWS[1]);
    expect(address()).toBe("");
  });
});

/** Won things only, until the address says to show all, as Bills opens on Unpaid. */
function WonThings({ all }: { all: Row[] | undefined }) {
  const [params] = useSearchParams();
  const showingAll = params.get("stage") === "all";
  const note: FilterNote<Row> = {
    all,
    none: "No won things.",
    words: "won things",
    matchUnderAll: (count) => `${plural(count, "thing")} ${count === 1 ? "matches" : "match"} under All.`,
    showAll: (next) => next.set("stage", "all"),
  };
  return (
    <DataTable
      noun="thing"
      rows={showingAll ? all : all?.filter((row) => row.stage === "won")}
      columns={COLUMNS}
      defaultSort={{ id: "name", desc: false }}
      rowId={(row) => row.id}
      rowName={(row) => row.name}
      rowHref={(row) => `/things/${row.id}`}
      onAdd={vi.fn()}
      onEdit={vi.fn()}
      onDelete={vi.fn()}
      filterNote={showingAll ? undefined : note}
    />
  );
}

function showWon(all: Row[] | undefined, at = "/") {
  render(
    <MemoryRouter initialEntries={[at]}>
      <WonThings all={all} />
      <Address />
    </MemoryRouter>,
  );
}

const NONE_WON = ROWS.filter((row) => row.stage !== "won");

describe("a filter that leaves rows out", () => {
  it("shows the rows under it as usual", () => {
    showWon(ROWS);
    expect(names()).toEqual(["Bravo"]);
  });

  it("says when none is under it, with a button that shows all", async () => {
    showWon(NONE_WON, "/?page=2");
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("No won things.")).toBeTruthy();
    expect(screen.queryByText("No things yet. Add the first one.")).toBeNull();
    await user().click(screen.getByRole("button", { name: "Show all things" }));
    expect(names()).toEqual(["alpha", "Charlie"]);
    expect(address()).toBe("?stage=all");
  });

  it("says when a search matches none under it, and offers to clear the search", () => {
    showWon(ROWS, "/?q=zzz");
    expect(screen.getByText('No won things match "zzz".')).toBeTruthy();
    expect(screen.getByRole("button", { name: "Clear search" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Show all things" })).toBeNull();
  });

  it("says how many match under all, with the button that shows them", async () => {
    showWon([...ROWS, { id: 4, name: "Delta", city: "Lima", stage: "new", amount: 5 }], "/?q=lima");
    expect(screen.getByText('No won things match "lima". 2 things match under All.')).toBeTruthy();
    await user().click(screen.getByRole("button", { name: "Show all things" }));
    expect(names()).toEqual(["Charlie", "Delta"]);
    expect(address()).toBe("?q=lima&stage=all");
  });

  it("counts a match under all only in the columns the search looks in", () => {
    showWon(ROWS, "/?q=10");
    expect(screen.getByText('No won things match "10".')).toBeTruthy();
  });

  it("stays as it was when the search is cleared", async () => {
    showWon(ROWS, "/?q=lima");
    await user().click(screen.getByRole("button", { name: "Clear search" }));
    expect(address()).toBe("");
    expect(names()).toEqual(["Bravo"]);
  });

  it("still invites the first row when there are none at all", () => {
    showWon([]);
    expect(screen.getByText("No things yet. Add the first one.")).toBeTruthy();
    expect(screen.queryByText("No won things.")).toBeNull();
  });

  it("says nothing while the rows are loading", () => {
    showWon(undefined);
    expect(screen.queryByText("No won things.")).toBeNull();
    expect(screen.queryByText("No things yet. Add the first one.")).toBeNull();
  });
});
