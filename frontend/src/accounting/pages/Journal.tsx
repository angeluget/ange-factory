import { AccountingPage } from "./AccountingPage";

export function Journal() {
  return (
    <AccountingPage
      name="Journal"
      coming="It will list every journal entry with its date, accounts and amounts, and link to the invoice, payment or bill it came from."
    />
  );
}
