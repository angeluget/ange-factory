## UI check of http://localhost:5173

Checked:

- **Pages:** the four Accounting pages, plus the top bar on the dashboard, Organizations and Invoices. All were checked in light and dark at 1280, 1440, 1679, 1680 and 1920 wide, 900 high.
- **Navigation:**
  - `/accounting` redirects to Profit and loss, and Back returns to the page you came from, both after clicking the link and after typing the address.
  - All four page links work, with Back and Forward between them.
  - Reload works, and the Accounting link on Journal goes to Profit and loss.
  - `/accounting/` also lands on Profit and loss. `/accounting/nope` shows "This page no longer exists".
- **Keyboard:** Tab reaches Accounting after Bills, then Search, the menu and the four page links, and Enter opens the section. The focus ring is 2px Cerulean, lighter in dark mode.
- **Menu and search:** the user menu opens at 1280 and 1680, lined up with its button. The search box takes focus.
- **Console and network:** no errors or warnings, and nothing loaded from outside this computer.

Not checked:

- Search results, because I can't type.
- The sign-in screen, the System theme and reduced motion.
- The top bar on the other sections, which use the same component.
- A real 15px scrollbar, because this browser's takes no width. Taking 15px off the measured spare room leaves about 38px at 1280 and 14px at 1680, which matches the spec.
- A before-and-after comparison, since I didn't run `main`. Where I say a problem was there before, I judged that from the code.

Screenshots, all in `.playwright-mcp/`:

- `<page>-<light|dark>-<1280|1440|1679|1680|1920>.png`, where the page is `dashboard`, `organizations`, `invoices`, `profit-and-loss`, `balance-sheet`, `journal` or `aged-balances`
- `focus-accounting-dashboard-<mode>-1440.png`
- `focus-accounting-journal-<mode>-<1440|1680>.png`
- `focus-sub-balance-sheet-journal-<mode>-<1440|1680>.png`
- `focus-sub-journal-journal-<mode>-<1440|1680>.png`
- `accounting-hover-<mode>-1440.png`
- `user-menu-<mode>-<1280|1680>.png`
- `search-focus-<mode>-<1280|1680>.png`

The app is left signed in as Alex Rivera, in Light mode, at 1440 by 900.

### Broken

None.

### Off-brand

None.

### Nits

1. **Dashboard, light, 1280: the "Deals won in December" heading wraps onto two lines.** Nothing is cut off or overlapping. It's in a dashboard panel rather than the top bar, so it looks like it was there before this branch. Screenshot: `.playwright-mcp/dashboard-light-1280.png`. Judged from the screenshot.

### Looked right

- **Top bar:** all ten sections fit on one line at every width, with no wrapping, clipped text or horizontal scrolling.
  - Up to 1679 there are no icons, the padding is 6px and the search box is 140px.
  - From 1680 all ten icons show, the padding is 12px and the search box is 180px.
  - The date stays on one line, and the menu button stays a 32px circle.
- **Current section:** Accounting is a Sea Green pill with Midnight text on all four pages, in both modes.
- **Accounting page links:** they're in the spec's order. The current one is a semibold pill in the panel color, and the others take the panel color under the pointer.
- **Profit and loss:** the heading, the two centered sentences in muted ink and the tab title "Profit and loss | Accountable" match the spec.
- **Balance sheet:** the text and tab title match the spec.
- **Journal:** the text and tab title match the spec.
- **Aged balances:** the text and tab title match the spec.
- **Look of the four pages:** Instrument Sans headings, 16px rounded panels with no outline or shadow, and the spec's colors in both modes. They read no report data, only the signed-in person and the app's shared lists.
