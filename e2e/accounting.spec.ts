import type { APIRequestContext, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { API, addLinkedDeal, addOrganization, addProduct, chooseInPicker, isoDay, resetToSampleData } from "./helpers";

// A fresh copy each time, so the books hold the sample data's entries and this test's alone.
test.beforeEach(resetToSampleData);

const PAGES = [
  { path: "/accounting/profit-and-loss", name: "Profit and loss" },
  { path: "/accounting/balance-sheet", name: "Balance sheet" },
  { path: "/accounting/journal", name: "Journal" },
  { path: "/accounting/aged-balances", name: "Aged balances" },
];

function pageLinks(page: Page) {
  return page.getByRole("navigation", { name: "Accounting pages" });
}

async function expectPage(page: Page, { path, name }: (typeof PAGES)[number]) {
  await expect(page).toHaveURL(new RegExp(`${path}$`));
  await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Accounting");
  await expect(page.getByText(/^This report is coming soon\. It will /)).toBeVisible();
  await expect(page).toHaveTitle(`${name} | Accountable`);
  await expect(pageLinks(page).getByRole("link", { name })).toHaveAttribute("aria-current", "page");
}

test("the top bar leads to each of the four pages, which survive a refresh, and Back leaves the section", async ({
  page,
}) => {
  await page.goto("/bills");
  await expect(page.getByRole("heading", { level: 1, name: "Bills" })).toBeVisible();
  const section = page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: "Accounting" });
  await section.click();
  await expectPage(page, PAGES[0]);

  await page.goBack();
  await expect(page.getByRole("heading", { level: 1, name: "Bills" })).toBeVisible();
  await page.goForward();

  for (const accounting of PAGES) {
    await pageLinks(page).getByRole("link", { name: accounting.name }).click();
    await expectPage(page, accounting);
    await page.reload();
    await expectPage(page, accounting);
    await expect(section).toHaveAttribute("aria-current", "page");
  }
  await page.goBack();
  await expectPage(page, PAGES[2]);
});

test("the four pages follow light and dark mode", async ({ page }) => {
  await page.goto(PAGES[0].path);
  for (const [theme, panel] of [
    ["Dark", "rgb(11, 50, 64)"],
    ["Light", "rgb(255, 255, 255)"],
  ]) {
    await page
      .getByRole("banner")
      .getByRole("button", { name: /^Menu for / })
      .click();
    await page.getByRole("menu").getByRole("menuitemradio", { name: theme }).click();
    await expect(page.getByRole("menu")).toHaveCount(0);
    for (const accounting of PAGES) {
      await pageLinks(page).getByRole("link", { name: accounting.name }).click();
      await expectPage(page, accounting);
      await expect(page.getByRole("main").locator("section")).toHaveCSS("background-color", panel);
    }
  }
});

/** Each account's balance today, in cents, from the books. */
async function balances(request: APIRequestContext): Promise<Record<string, number>> {
  const reply = await request.get(`${API}/accounting/balances`);
  expect(reply.ok()).toBe(true);
  const { accounts }: { accounts: { account: string; balance_cents: string }[] } = await reply.json();
  return Object.fromEntries(accounts.map((row) => [row.account, Number(row.balance_cents)]));
}

test("on the sample data the books' cash today is the dashboard's", async ({ page, request }) => {
  await page.goto("/");
  const figure = page
    .getByRole("region", { name: "Cash flow" })
    .locator("span.block")
    .filter({ hasText: /^Cash today$/ })
    .locator("xpath=..");
  await expect(figure).toContainText("$");
  const [, minus, dollars, cents] = /(-?)\$([\d,]+)\.(\d\d)/.exec((await figure.textContent())!)!;
  const shown = (Number(dollars.replaceAll(",", "")) * 100 + Number(cents)) * (minus ? -1 : 1);

  expect((await balances(request)).cash).toBe(shown);
});

test("an invoice, its payment and a paid bill made in the app each move the books", async ({ page, request }) => {
  const { deal } = await addLinkedDeal(request, "Booked", { stage: "won", close_date: isoDay() });
  await addProduct(request, "Booked license", { unit_price_cents: 100000 });
  await addOrganization(request, "Booked Supplies");
  const before = await balances(request);
  const moved = async (account: string) => (await balances(request))[account] - before[account];

  await page.goto(`/deals/${deal.id}`);
  await page.getByRole("region", { name: "Invoices" }).getByRole("button", { name: "New invoice" }).click();
  await page.getByRole("button", { name: "Add line" }).click();
  await page.getByPlaceholder("Search products").fill("Booked license");
  await page.getByRole("option", { name: /Booked license/ }).click();
  await expect(page.getByTestId("draft-line").filter({ hasText: "Booked license" })).toHaveCount(1);
  await page.getByRole("button", { name: "Issue invoice" }).click();
  const issuing = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/issue"),
  );
  await page
    .getByRole("alertdialog", { name: "Issue this invoice?" })
    .getByRole("button", { name: "Issue invoice" })
    .click();
  const issued: { total_cents: number } = await (await issuing).json();
  expect(await moved("receivable")).toBe(issued.total_cents);
  expect(await moved("revenue")).toBe(100000);

  await page.getByRole("button", { name: "Record payment" }).click();
  const paying = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/payments"),
  );
  await page.getByRole("dialog", { name: "Record payment" }).getByRole("button", { name: "Record payment" }).click();
  expect((await paying).ok()).toBe(true);
  expect(await moved("receivable")).toBe(0);
  expect(await moved("cash")).toBe(issued.total_cents);

  await page.goto("/bills");
  await page.getByRole("button", { name: "Add bill" }).click();
  await chooseInPicker(page, "Supplier", "Booked Supplies");
  const dialog = page.getByRole("dialog").first();
  await dialog.getByLabel("Bill number").fill("BOOK-1");
  await dialog.getByLabel("Category").selectOption("Travel");
  await dialog.getByLabel("Amount").fill("250");
  await dialog.getByLabel("Paid on").fill(isoDay());
  await dialog.getByRole("button", { name: "Save bill" }).click();
  await expect(page.getByText("Bill saved.")).toBeVisible();
  expect(await moved("expense_travel")).toBe(25000);
  expect(await moved("payable")).toBe(0);
  expect(await moved("cash")).toBe(issued.total_cents - 25000);
});
