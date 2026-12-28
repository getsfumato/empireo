# Terms, privacy and refunds

`/terms`, `/privacy` and `/refunds`, in English and Spanish. The texts are in `apps/web/content/legal/`, and what only the
operator can say is in `FACTS` (`apps/web/lib/legal.ts`).

They are drafts while a fact is missing: the pages say so, search engines are told to leave them out, and nothing links to
them. Filling in the last fact puts them in force, with links on the landing and on the billing page.

Before that:

1. Fill in the company, address, contact, hosting provider, and governing law.
2. Have a lawyer read both languages. These were not written by one. To look at with care: the limit on liability, consumer
   law where customers live (the European Union, Argentina), and transfers of data between countries.
3. Decide what is a proposal here: 14 days to ask for a refund, 30 days of notice, 5 working days to answer, 18 years old.
4. Check that the promises can be kept. Two have no tool yet and are done by hand: deleting the stored files of a closed
   account (#26, #64), and emailing people before a change.
5. Set `effective`.

A refund is made at Polar, on the order. It returns the money and does not end the subscription, so end it there too: the
account then moves to Free. The app does nothing by itself with a refund.

They describe what the app does. Whoever changes what it keeps, who handles it, or what happens when an account is closed
changes the privacy policy in the same pull request.
