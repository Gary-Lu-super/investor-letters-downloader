# Berkshire Hathaway Shareholder Letters Downloader

**English** | [繁體中文](README.zh-TW.md)

> Download every Berkshire Hathaway shareholder letter (1977 – latest) from the official site to **your own machine**. If you want, one extra flag also adds them to NotebookLM.

> 📌 **This repository contains code only — no letter content.** You download the letters yourself, from the official source, onto your own computer. See the [copyright notice](#copyright-notice).

| | What it does | What you need |
|---|---|---|
| **Default** | Downloads all the letters into a local folder | Python only — no account of any kind |
| **Optional** `--notebook` | After downloading, also adds them to a Gemini Notebook (NotebookLM) notebook | A Google account and a one-time authorization setup |

---

## Installation

```bash
git clone https://github.com/Gary-Lu-super/investor-letters-downloader.git
cd investor-letters-downloader

# A virtual environment is recommended
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\activate            # Windows PowerShell

pip install -e .
```

Requires Python 3.9 or later.

---

## Usage

### Download to your machine (default)

```bash
python -m shareholder_letters
```

That's it. All the letters are saved to `data/berkshire/` (about 11 MB). Nothing is uploaded anywhere.

```bash
# Choose the folder
python -m shareholder_letters --out ~/Documents/berkshire-letters

# Only a range of years
python -m shareholder_letters --start-year 2000 --end-year 2024
```

Running it again skips files you already have, so running it once a year picks up just the new letter.

### Optional: add to NotebookLM

```bash
pip install -e ".[notebook]"
python -m shareholder_letters --notebook
```

This downloads to your machine as usual, then uses Google's official Gemini Notebook API (the product formerly called NotebookLM) to create a notebook and add each year's letter as a source.
It needs a one-time Google authorization setup (about 5 minutes); the steps are in [docs/notebooklm.md](docs/notebooklm.md).

Without `--notebook` the program never contacts Google and needs no Google packages.

---

## Output layout

```
data/berkshire/               # git-ignored
├── original/                 # files as published on the official site
│   ├── 1977_berkshire_letter.html
│   ├── ...
│   ├── 1998_berkshire_letter.pdf
│   └── ...
└── text/                     # plain-text versions of 1977–1997
    ├── 1977_berkshire_letter.txt
    └── ...
```

| Years | Format on the site | Local files |
|---|---|---|
| 1977 – 1997 | HTML | `original/*.html`, plus an easy-to-read, searchable `text/*.txt` copy |
| 1998 – latest | PDF | `original/*.pdf` |

Source: <https://www.berkshirehathaway.com/letters/letters.html>

---

## Options

| Option | Description |
|---|---|
| `--out DIR` | Download folder (default `data/berkshire`) |
| `--start-year` / `--end-year` | Year range (default 1977 – latest) |
| `--skip-download` | Do not contact the official site; use files already downloaded |
| `--notebook` | Optional: add the letters to NotebookLM after downloading. Related options are in [docs/notebooklm.md](docs/notebooklm.md) |

Full list: `python -m shareholder_letters --help`

---

## Copyright notice

**This repository contains only code and documentation. It does not contain or distribute the content of any shareholder letter.**

- The letters are copyrighted by their author and Berkshire Hathaway (the official site itself states that the letters include copyrighted material).
  This project's MIT license **covers the code only**, not any document you download with it.
- The program simply fetches the letters from the **official public source** onto **your own machine**, for personal reading and research.
- Do not commit downloaded files to a repository, post them publicly, or redistribute them in any other way. Keep any notebook that holds these letters private.
- Downloaded data (`data/`, and formats such as `*.pdf`, `*.html`, `*.txt`) and all credential files are excluded by `.gitignore`.
  `tests/test_repo_clean.py` checks that git tracks no letter-like files, credentials, or unusually large files. Please run `pytest` before opening a pull request.
- If you are a rights holder and believe something here is inappropriate, please open an issue.

---

## Development and tests

```bash
pip install -e ".[notebook,dev]"
pytest
```

The tests run entirely offline on synthetic fixtures; they contain no real letter text.

## Project layout

```
investor-letters-downloader/
├── README.md                       # English
├── README.zh-TW.md                 # 繁體中文
├── LICENSE
├── pyproject.toml
├── requirements.txt
├── .gitignore
├── src/
│   └── shareholder_letters/
│       ├── __init__.py
│       ├── __main__.py             # python -m shareholder_letters
│       └── fetch_berkshire.py      # download + optional NotebookLM sync
├── docs/
│   ├── notebooklm.md               # NotebookLM setup and limits (English)
│   └── notebooklm.zh-TW.md         # same, in Traditional Chinese
├── tests/                          # offline tests + repository content check
└── data/                           # git-ignored — where downloads land
```

## Notes

- Downloads use only the official public pages, with a 1-second pause between requests.
- The program identifies itself to the site by its own name, `shareholder-letters/<version>`, rather than posing as a browser.
- Files are written to a temporary name and then renamed, so an interrupted run never leaves a truncated file. PDFs are checked by their header so an error page is never saved as a PDF.
- The 1998–2002 PDFs have irregular file names on the site (for example `final1999pdf.pdf`); a lookup table is built in.
- The latest year defaults to last year (the letter for year N is published early in year N+1). If the site has not published it yet, you see `not published yet`, which is not counted as a failure.

## License

MIT (code only) — see [LICENSE](LICENSE).
