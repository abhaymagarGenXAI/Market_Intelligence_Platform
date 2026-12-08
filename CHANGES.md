# What changed

## Functional fixes

**Financial screener**
- Every "crore" / "lakh crore" input was rejected.
- Behind that error, the crore conversion for ₹ billion metrics was wrong by a factor of 10,000.
- "5 billion" on Market Cap was converted wrongly; "1.25x" was rejected.
- Negative values (losses, negative growth) could not be filtered.
- Large default values were written in scientific notation and then rejected.
- A range applied in one sector stayed applied in another; inputs went stale.
- Companies with a missing value were hidden before any filter was applied.
- The "reset the filter" message had no Reset button.
- The Market Cap help text gave a wrong example.
- Table columns held text, so sorting by a number column was alphabetical.

**Data**
- EBITDA was missing from the company detail, comparison table, CSV and AI prompt
  (column name mismatch).
- Several sectors had two "#1" companies and two leaders. Rank, leader and count
  are now recomputed on load with `financial.py`'s market-cap rule. The Excel
  file itself is not modified.

**Comparison page**
- Values showed as raw floats (0.1661016...). The AI received them without units.
- Page references were printed twice in technology cells.
- The benchmark chart ignored rank order.

**AI assistant**
- `<br>` appeared literally inside tables; `$` amounts could render as maths.
- The AI was not given EPS, LTP, EBITDA or Debt, and got unitless numbers.
- A company name containing a sector word (e.g. "Energy") pulled in that sector's leader.
- "Compare A and B" also added both sector leaders.
- Annual-report links looked for a file that does not exist.
- Page references leaked into answers when sources were switched off.
- A missing API key gave a generic failure.

**Reliability and speed**
- A failed AI summary was retried on every click; there is now a Retry button.
- Technology data preparation and semantic embeddings are cached.
- Fuzzy company-name matching skips impossible candidates early.

## UI
Shared design system (`utils/ui.py`, `.streamlit/config.toml`), new sidebar,
KPI cards, readable comparison tables, tabbed comparison page, highlighted
benchmark chart, chat starter questions, and phone-width layouts.

## Behaviour you might notice
- No filter is applied until you press **Apply filter**.
- The sector (and company) selection follows you between pages.
- A sector leader is added to a chat comparison only when you ask for it or name
  a single company.
- Market cap below ₹0.01 lakh crore is shown in ₹ crore.

## Not changed / worth checking
- The AI features were tested with a stand-in for Groq, not the real service.
- Some source figures look implausible (EBITDA margin up to about 18,900%).
  Check them in `financial.py` before relying on them.
- The data pipeline was not run. The included company workbook has a sheet named
  `Sheet1`, while `save_urls.py` expects `All Companies`; regenerate the list
  (stage 1) or rename the sheet before running later stages.
- The pipeline also reads `SERPER_API_KEY`, which the README does not list.
- Chat follow-ups such as "what about their cloud?" still need the company name.
- ROCE is not in the financial workbook, so it does not appear.
