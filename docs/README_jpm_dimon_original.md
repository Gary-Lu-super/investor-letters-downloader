# JPMorgan Chase Dimon Shareholder Letters

Years collected: 2005-2025
Official source index: https://www.jpmorganchase.com/ir/annual-report

Folder layout:

- `pdf/`: downloaded source PDFs
- `txt/`: extracted plain text, one file per year
- `markdown/by_year/`: extracted Markdown wrapper, one file per year
- `combined/all_jpmorgan_chase_dimon_shareholder_letters.md`: all letters combined
- `metadata/manifest.csv` and `metadata/manifest.json`: source URL, file size, checksum, and text length

PDF extraction uses PyMuPDF when installed, otherwise pypdf.

Note: the 2005 PDF contains both William B. Harrison Jr. and James Dimon letters; the extracted text output trims it to the James Dimon portion.
