#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Investor Letters Batch Downloader + Google Drive + NotebookLM
Covers: Buffett, Howard Marks, Bill Ackman, Larry Fink, Jamie Dimon, Charlie Munger

Usage:
  python download_investor_letters.py
  python download_investor_letters.py --gdrive
  python download_investor_letters.py --gdrive --notebook
  python download_investor_letters.py --skip-download --gdrive
  python download_investor_letters.py --only buffett --gdrive   # Berkshire letters only

Dependencies:
  pip install requests beautifulsoup4 tqdm
  pip install google-api-python-client google-auth-oauthlib  # optional, --gdrive only
"""

import io, os, re, sys, time, pickle, argparse, webbrowser, requests
from pathlib import Path
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from tqdm import tqdm

try:  # package import (python -m shareholder_letters investors)
    from .fetch_berkshire import letter_sources as berkshire_letter_sources
except ImportError:  # executed directly as a script
    from fetch_berkshire import letter_sources as berkshire_letter_sources

# Fix Windows console UTF-8 encoding
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

OUTPUT_DIR = Path("investor_letters")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"}
DELAY = 1.0
GDRIVE_FOLDER_NAME = "InvestorLetters"
SCOPES = ["https://www.googleapis.com/auth/drive"]

# === Core utilities =========================================================
def make_dir(investor):
    p = OUTPUT_DIR / investor
    p.mkdir(parents=True, exist_ok=True)
    return p

def safe_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "_", name).strip()

def download_file(url, dest, label=""):
    if dest.exists():
        print(f"  [SKIP] {dest.name}")
        return True
    try:
        r = requests.get(url, headers=HEADERS, timeout=30, stream=True)
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        with open(dest, "wb") as fh, tqdm(total=total, unit="B", unit_scale=True, desc=f"  -> {dest.name[:40]}", leave=False) as bar:
            for chunk in r.iter_content(8192):
                fh.write(chunk)
                bar.update(len(chunk))
        print(f"  [OK] {label or dest.name}")
        return True
    except Exception as e:
        print(f"  [FAIL] {url} -- {e}")
        return False

def scrape_pdf_links(url, base_url=None, keyword=""):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            text = a.get_text(strip=True)
            if ".pdf" in href.lower():
                full = urljoin(base_url or url, href)
                if not keyword or keyword.lower() in text.lower() or keyword.lower() in href.lower():
                    links.append((text, full))
        return links
    except Exception as e:
        print(f"  [WARN] Cannot scrape {url}: {e}")
        return []

# === 1. Warren Buffett - Berkshire Hathaway (1977-2025) =====================
def download_buffett():
    print("\n--- Warren Buffett (Berkshire Hathaway) ---")
    d = make_dir("01_warren_buffett")
    # URLs come from fetch_berkshire: the 1998-2002 PDFs do not follow the
    # {year}ltr.pdf pattern, and the year range tracks the latest letter.
    for src in berkshire_letter_sources():
        if src.kind == "pdf":
            download_file(src.url, d / f"{src.year}_letter.pdf", f"{src.year} (PDF)")
        else:
            dest = d / f"{src.year}_letter.html"
            if not dest.exists():
                try:
                    r = requests.get(src.url, headers=HEADERS, timeout=15)
                    r.raise_for_status()
                    dest.write_text(r.text, encoding="utf-8", errors="replace")
                    print(f"  [OK] {src.year} (HTML)")
                except Exception as e:
                    print(f"  [FAIL] {src.year}: {e}")
            else:
                print(f"  [SKIP] {src.year}")
        time.sleep(DELAY)

# === 2. Howard Marks - Oaktree Capital (1990-present) =======================
def download_howard_marks():
    print("\n--- Howard Marks (Oaktree Capital) ---")
    d = make_dir("02_howard_marks")
    download_file("https://www.oaktreecapital.com/docs/default-source/memos/the-complete-collection.pdf",
                  d / "complete_collection_1990_to_latest.pdf", "Complete Collection (1990-latest)")
    time.sleep(DELAY)
    print("  [SCAN] Scraping Oaktree insights page...")
    memo_links = scrape_pdf_links("https://www.oaktreecapital.com/insights",
                                   base_url="https://www.oaktreecapital.com", keyword="memo")
    known_memos = [
        ("nobody-knows-yet-again", "Nobody_Knows_Yet_Again"),
        ("the-calculus-of-value", "The_Calculus_of_Value"),
        ("coming-into-focus", "Coming_Into_Focus"),
        ("cockroaches-in-the-coal-mine", "Cockroaches_in_the_Coal_Mine"),
        ("dare-to-be-great-ii", "Dare_to_Be_Great_II"),
        ("the-best-of", "The_Best_Of"),
        ("sea-change", "Sea_Change"),
        ("further-thoughts-on-sea-change", "Further_Thoughts_on_Sea_Change"),
        ("on-bubble-watch", "On_Bubble_Watch"),
        ("the-anatomy-of-a-recession", "Anatomy_of_a_Recession"),
        ("mysterious", "Mysterious"),
        ("uncertainty", "Uncertainty"),
        ("risk-revisited-again", "Risk_Revisited_Again"),
        ("investing-without-people", "Investing_Without_People"),
        ("something-of-value", "Something_of_Value"),
        ("i-beg-to-differ", "I_Beg_to_Differ"),
        ("you-cant-predict-you-can-prepare", "You_Cant_Predict_You_Can_Prepare"),
        ("taking-the-temperature", "Taking_the_Temperature"),
        ("the-merits-of-merger", "The_Merits_of_Merger"),
        ("time-for-thinking", "Time_for_Thinking"),
        ("the-impact-of-debt", "The_Impact_of_Debt"),
        ("on-the-couch", "On_the_Couch"),
        ("nobody-knows-ii", "Nobody_Knows_II"),
        ("mastering-the-market-cycle", "Mastering_the_Market_Cycle"),
        ("there-they-go-again-again", "There_They_Go_Again_Again"),
        ("getting-lucky", "Getting_Lucky"),
        ("the-route-to-performance", "The_Route_to_Performance"),
    ]
    base = "https://www.oaktreecapital.com/docs/default-source/memos/"
    for slug, fname in known_memos:
        download_file(f"{base}{slug}.pdf", d / f"{fname}.pdf", fname)
        time.sleep(DELAY)
    if memo_links:
        print(f"  [INFO] {len(memo_links)} additional memos found on page, downloading...")
        for text, url in memo_links:
            fname = safe_filename(text or urlparse(url).path.split("/")[-1])
            download_file(url, d / f"{fname}.pdf", fname)
            time.sleep(DELAY)

# === 3. Bill Ackman - Pershing Square Holdings (2014-present) ===============
def download_bill_ackman():
    print("\n--- Bill Ackman (Pershing Square Holdings) ---")
    d = make_dir("03_bill_ackman")
    print("  [SCAN] Scraping Pershing Square materials page...")
    links = scrape_pdf_links("https://pershingsquareholdings.com/materials/",
                              base_url="https://pershingsquareholdings.com")
    filtered = [(t, u) for t, u in links if any(k in t.lower() for k in ["letter", "annual report", "investor"])]
    if not filtered:
        print("  [WARN] Dynamic page - using known direct links as fallback...")
        fallback = [
            ("2023_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSH_2023.pdf"),
            ("2022_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSH_2022.pdf"),
            ("2021_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSH_2021.pdf"),
            ("2020_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSH_2020.pdf"),
            ("2019_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSH_2019.pdf"),
            ("2018_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSHZF_2018.pdf"),
            ("2017_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSHZF_2017.pdf"),
            ("2016_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSHZF_2016.pdf"),
            ("2015_Annual_Report", "https://www.annualreports.com/HostedData/AnnualReportArchive/p/OTC_PSHZF_2015.pdf"),
        ]
        for fname, url in fallback:
            download_file(url, d / f"{fname}.pdf", fname)
            time.sleep(DELAY)
    else:
        print(f"  [INFO] Found {len(filtered)} letters/annual reports")
        for text, url in filtered:
            fname = safe_filename(text) or "letter"
            download_file(url, d / f"{fname}.pdf", text)
            time.sleep(DELAY)

# === 4. Larry Fink - BlackRock (2012-present) ================================
def download_larry_fink():
    print("\n--- Larry Fink (BlackRock) ---")
    d = make_dir("04_larry_fink")
    print("  [SCAN] Scraping BlackRock chairman letter page...")
    links = scrape_pdf_links(
        "https://www.blackrock.com/corporate/investor-relations/larry-fink-annual-chairmans-letter",
        base_url="https://www.blackrock.com")
    if links:
        for text, url in links:
            fname = safe_filename(text or "fink_letter")
            download_file(url, d / f"{fname}.pdf", text)
            time.sleep(DELAY)
    else:
        print("  [INFO] Dynamic page - using known direct links as fallback...")
        # Annual letters to CEOs (2018-2024) - standalone PDFs
        ceo_letters = [
            (2024, "https://www.blackrock.com/corporate/literature/publication/2024-larry-fink-ceo-letter.pdf"),
            (2023, "https://www.blackrock.com/corporate/literature/publication/2023-larry-fink-annual-chairmans-letter.pdf"),
            (2022, "https://www.blackrock.com/corporate/literature/publication/2022-larry-fink-annual-chairmans-letter.pdf"),
            (2021, "https://www.blackrock.com/corporate/literature/publication/2021-larry-fink-annual-chairmans-letter.pdf"),
            (2020, "https://www.blackrock.com/corporate/literature/publication/2020-larry-fink-annual-chairmans-letter.pdf"),
            (2019, "https://www.blackrock.com/corporate/literature/publication/2019-larry-fink-annual-chairmans-letter.pdf"),
            (2018, "https://www.blackrock.com/corporate/literature/publication/2018-larry-fink-annual-chairmans-letter.pdf"),
        ]
        for year, url in ceo_letters:
            download_file(url, d / f"{year}_fink_ceo_letter.pdf", f"{year} CEO Letter")
            time.sleep(DELAY)
        # Annual reports 2012-2023 via annualreports.com (contain shareholder letters)
        annual_reports = [
            (2023, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2023.pdf"),
            (2022, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2022.pdf"),
            (2021, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2021.pdf"),
            (2020, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2020.pdf"),
            (2019, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2019.pdf"),
            (2018, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2018.pdf"),
            (2017, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2017.pdf"),
            (2016, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2016.pdf"),
            (2015, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2015.pdf"),
            (2014, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2014.pdf"),
            (2013, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2013.pdf"),
            (2012, "https://www.annualreports.com/HostedData/AnnualReportArchive/b/NYSE_BLK_2012.pdf"),
        ]
        for year, url in annual_reports:
            download_file(url, d / f"{year}_blackrock_annual_report.pdf", f"{year} Annual Report")
            time.sleep(DELAY)

# === 5. Jamie Dimon - JPMorgan Chase (2006-present) ==========================
def download_jamie_dimon():
    print("\n--- Jamie Dimon (JPMorgan Chase) ---")
    d = make_dir("05_jamie_dimon")
    print("  [SCAN] Scraping JPMorgan annual report page...")
    links = scrape_pdf_links("https://www.jpmorganchase.com/ir/annual-report/2024/ar-ceo-letters",
                              base_url="https://www.jpmorganchase.com")
    if links:
        for text, url in links:
            fname = safe_filename(text or "dimon_letter")
            download_file(url, d / f"{fname}.pdf", text)
            time.sleep(DELAY)
    else:
        print("  [INFO] Dynamic page - using known direct links as fallback...")
        # 2018-2024: standalone CEO letter PDFs
        direct_letters = [
            (2024, "https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/files/ceo-letters/2024-ceo-letter.pdf"),
            (2023, "https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/files/ceo-letters/2023-ceo-letter.pdf"),
            (2022, "https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/files/ceo-letters/2022-ceo-letter.pdf"),
            (2021, "https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/files/ceo-letters/2021-ceo-letter.pdf"),
            (2020, "https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/files/ceo-letters/2020-ceo-letter.pdf"),
            (2019, "https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/files/ceo-letters/2019-ceo-letter.pdf"),
            (2018, "https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/files/ceo-letters/2018-ceo-letter.pdf"),
        ]
        for year, url in direct_letters:
            download_file(url, d / f"{year}_dimon_ceo_letter.pdf", f"{year} CEO Letter")
            time.sleep(DELAY)
        # 2006-2017: letters embedded in annual reports via annualreports.com
        annual_reports = [
            (2017, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2017.pdf"),
            (2016, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2016.pdf"),
            (2015, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2015.pdf"),
            (2014, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2014.pdf"),
            (2013, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2013.pdf"),
            (2012, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2012.pdf"),
            (2011, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2011.pdf"),
            (2010, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2010.pdf"),
            (2009, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2009.pdf"),
            (2008, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2008.pdf"),
            (2007, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2007.pdf"),
            (2006, "https://www.annualreports.com/HostedData/AnnualReportArchive/j/NYSE_JPM_2006.pdf"),
        ]
        for year, url in annual_reports:
            download_file(url, d / f"{year}_jpmorgan_annual_report.pdf", f"{year} Annual Report")
            time.sleep(DELAY)

# === 6. Charlie Munger - Daily Journal Corporation (full history via SEC EDGAR)
def download_charlie_munger():
    """
    Charlie Munger's annual letters to shareholders are embedded in Daily Journal
    Corporation's 10-K filings (DJCO is SEC-reporting; CIK 0000783412). SEC EDGAR
    is the canonical, complete archive — superior to the Daily Journal IR page,
    which is a SPA and only exposes the latest report.
    """
    import json
    print("\n--- Charlie Munger (Daily Journal Corporation, via SEC EDGAR) ---")
    d = make_dir("06_charlie_munger")

    cik_padded = "0000783412"
    cik_int = "783412"
    sec_headers = {
        **HEADERS,
        # SEC requires a User-Agent identifying the requester. See:
        # https://www.sec.gov/os/accessing-edgar-data
        "User-Agent": "Shareholder Letters Archive research@example.com",
        "Accept-Encoding": "gzip, deflate",
    }

    submissions_url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
    print(f"  [SCAN] Fetching SEC EDGAR submissions index (CIK {cik_padded})...")
    try:
        r = requests.get(submissions_url, headers=sec_headers, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  [FAIL] Cannot fetch SEC submissions: {e}")
        return

    filings = []  # (filing_date, accession, primary_doc)

    def collect(block):
        forms = block.get("form", [])
        accs = block.get("accessionNumber", [])
        docs = block.get("primaryDocument", [])
        dates = block.get("filingDate", [])
        for form, acc, doc, fd in zip(forms, accs, docs, dates):
            # Include amendments too — 10-K/A may carry corrected Chairman's Letter
            if form in ("10-K", "10-K/A", "10-KSB", "10-KSB/A"):
                filings.append((fd, acc, doc, form))

    collect(data.get("filings", {}).get("recent", {}))

    # Pagination: older filings live in separate JSON files
    for older in data.get("filings", {}).get("files", []):
        older_url = f"https://data.sec.gov/submissions/{older['name']}"
        try:
            rr = requests.get(older_url, headers=sec_headers, timeout=30)
            rr.raise_for_status()
            collect(rr.json())
            time.sleep(DELAY)
        except Exception as e:
            print(f"  [WARN] Cannot fetch older filings page {older['name']}: {e}")

    if not filings:
        print("  [WARN] No 10-K filings found on SEC EDGAR")
        return

    print(f"  [INFO] Found {len(filings)} 10-K filings on SEC EDGAR")

    for filing_date, acc, primary, form in sorted(filings):
        year = filing_date[:4]
        acc_clean = acc.replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_clean}/{primary}"
        ext = Path(primary).suffix or ".htm"
        suffix = "10ka" if form.endswith("/A") else "10k"
        dest = d / f"{year}_djco_{suffix}{ext}"
        if dest.exists():
            print(f"  [SKIP] {dest.name}")
            time.sleep(DELAY)
            continue
        try:
            rr = requests.get(url, headers=sec_headers, timeout=60)
            rr.raise_for_status()
            dest.write_bytes(rr.content)
            print(f"  [OK] {year} {form} ({len(rr.content):,} bytes) -> {dest.name}")
        except Exception as e:
            print(f"  [FAIL] {year} {form}: {e}")
        time.sleep(DELAY)

# === Google Drive Integration ================================================
def _check_gdrive_deps():
    try:
        import googleapiclient, google_auth_oauthlib  # noqa: F401
        return True
    except ImportError:
        print("\n  [ERROR] Missing Google API packages. Run:")
        print("     pip install google-api-python-client google-auth-oauthlib")
        return False

def get_gdrive_service():
    """
    Returns an authorized Google Drive API service.
    First run opens browser for OAuth2; token cached in gdrive_token.pickle.

    One-time setup:
      1. https://console.cloud.google.com -> Create project
      2. APIs & Services -> Enable Google Drive API
      3. Credentials -> OAuth client ID -> Desktop app -> Download JSON
      4. Rename JSON to credentials.json, place next to this script
    """
    from googleapiclient.discovery import build
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    token_path = Path("gdrive_token.pickle")
    creds_path = Path("credentials.json")
    if not creds_path.exists():
        print("\n  [ERROR] credentials.json not found.")
        print("  1. https://console.cloud.google.com -> Enable Google Drive API")
        print("  2. Credentials -> OAuth client ID -> Desktop app -> Download JSON")
        print("  3. Rename to credentials.json, place next to this script")
        return None
    creds = None
    if token_path.exists():
        with open(token_path, "rb") as fh:
            creds = pickle.load(fh)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "wb") as fh:
            pickle.dump(creds, fh)
    return build("drive", "v3", credentials=creds)

def _gdrive_find_or_create_folder(service, name, parent_id=None):
    q = f"name='{name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    if parent_id:
        q += f" and '{parent_id}' in parents"
    res = service.files().list(q=q, spaces="drive", fields="files(id)").execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]
    meta = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent_id:
        meta["parents"] = [parent_id]
    return service.files().create(body=meta, fields="id").execute()["id"]

def _gdrive_upload_one(service, file_path, folder_id):
    from googleapiclient.http import MediaFileUpload
    q = f"name='{file_path.name}' and '{folder_id}' in parents and trashed=false"
    res = service.files().list(q=q, fields="files(id)").execute()
    if res.get("files"):
        print(f"  [SKIP] Already on GDrive: {file_path.name}")
        return res["files"][0]["id"]
    mime = "application/pdf" if file_path.suffix == ".pdf" else "text/html"
    media = MediaFileUpload(str(file_path), mimetype=mime, resumable=True)
    meta = {"name": file_path.name, "parents": [folder_id]}
    try:
        f = service.files().create(body=meta, media_body=media, fields="id").execute()
        print(f"  [UP] Uploaded: {file_path.name}")
        return f.get("id")
    except Exception as e:
        print(f"  [FAIL] Upload failed {file_path.name}: {e}")
        return None

def upload_all_to_gdrive(service, folders=None):
    """Upload investor_letters/ files to Google Drive. Returns (root_id, file_ids, url).

    folders: names of the investor sub-folders to upload; None uploads all of them.
    """
    print("\n" + "=" * 55)
    print("  Uploading to Google Drive...")
    print("=" * 55)
    root_id = _gdrive_find_or_create_folder(service, GDRIVE_FOLDER_NAME)
    all_ids = []
    for investor_dir in sorted(OUTPUT_DIR.iterdir()):
        if not investor_dir.is_dir():
            continue
        if folders is not None and investor_dir.name not in folders:
            continue
        print(f"\n  [DIR] {investor_dir.name}")
        folder_id = _gdrive_find_or_create_folder(service, investor_dir.name, root_id)
        for fp in sorted(investor_dir.iterdir()):
            if fp.is_file():
                fid = _gdrive_upload_one(service, fp, folder_id)
                if fid:
                    all_ids.append(fid)
    link_info = service.files().get(fileId=root_id, fields="webViewLink").execute()
    drive_url = link_info.get("webViewLink", "")
    print(f"\n  [LINK] Google Drive folder:\n     {drive_url}")
    return root_id, all_ids, drive_url

# === NotebookLM Integration ==================================================
def open_notebooklm(drive_url=""):
    """Opens NotebookLM and prints step-by-step import instructions."""
    print("\n" + "=" * 55)
    print("  NotebookLM Integration")
    print("=" * 55)
    print()
    print("  Google Drive files cannot be added through the Gemini Notebook")
    print("  (NotebookLM) API yet, so import them by hand with the steps below.")
    print("  For Berkshire letters, this adds them automatically via the API:")
    print("    python -m shareholder_letters berkshire --notebook")
    print("  Recommended: create one notebook per investor for best results.")
    print()
    print("  Steps:")
    print("  1. Open https://notebooklm.google.com/")
    print("  2. Click '+ New Notebook'")
    print("  3. Click 'Add Sources' -> 'Google Drive'")
    if drive_url:
        print(f"  4. Navigate to your InvestorLetters folder:")
        print(f"     {drive_url}")
    else:
        print("  4. Search for 'InvestorLetters' and select files")
    print("  5. Wait for processing, then start asking questions")
    print()
    print("  Suggested notebook structure (max 50 sources each):")
    for title, folders in [
        ("[1] Buffett Letters 1977-2025", "01_warren_buffett/"),
        ("[2] Howard Marks Memos 1990-Now", "02_howard_marks/"),
        ("[3] Ackman + Fink Letters", "03_bill_ackman/ + 04_larry_fink/"),
        ("[4] Dimon + Munger Letters 2006-2023", "05_jamie_dimon/ + 06_charlie_munger/"),
    ]:
        print(f"     {title}  (Sources: {folders})")
    print()
    print("  Sample questions to ask NotebookLM:")
    print("    - Compare each investor's view on risk and market cycles")
    print("    - What does Buffett say about long-term investing vs Marks on cycles?")
    print("    - Summarize Fink's ESG messaging across different years")
    try:
        webbrowser.open("https://notebooklm.google.com/")
        print("  [OK] Opened NotebookLM in browser")
    except Exception:
        print("  [WARN] Please visit https://notebooklm.google.com/ manually")


# === Main ===================================================================
# --only key -> (output sub-folder, downloader)
INVESTORS = {
    "buffett": ("01_warren_buffett", download_buffett),
    "marks": ("02_howard_marks", download_howard_marks),
    "ackman": ("03_bill_ackman", download_bill_ackman),
    "fink": ("04_larry_fink", download_larry_fink),
    "dimon": ("05_jamie_dimon", download_jamie_dimon),
    "munger": ("06_charlie_munger", download_charlie_munger),
}
INVESTOR_ALIASES = {"berkshire": "buffett"}


def parse_only(value):
    """'buffett,marks' -> ['buffett', 'marks'] (argparse type; rejects unknown names)."""
    keys = []
    for raw in value.split(","):
        key = raw.strip().lower()
        key = INVESTOR_ALIASES.get(key, key)
        if key not in INVESTORS:
            raise argparse.ArgumentTypeError(
                f"unknown investor '{raw.strip()}' (choose from: {', '.join(INVESTORS)})")
        if key not in keys:
            keys.append(key)
    return keys


def main():
    parser = argparse.ArgumentParser(
        description="Investor Letters Batch Downloader + Google Drive + NotebookLM")
    parser.add_argument("--gdrive", action="store_true",
                        help="Upload to Google Drive after downloading")
    parser.add_argument("--notebook", action="store_true",
                        help="Open NotebookLM with import instructions (use with --gdrive)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Skip download phase, go straight to GDrive upload")
    parser.add_argument("--only", type=parse_only, default=list(INVESTORS), metavar="NAMES",
                        help="Comma-separated investors to download/upload, e.g. 'buffett' "
                             f"(choices: {', '.join(INVESTORS)}; default: all)")
    args = parser.parse_args()

    print("=" * 55)
    print("  Investor Letters Batch Downloader")
    print("  Covers: Buffett / Howard Marks / Ackman")
    print("          Larry Fink / Jamie Dimon / Charlie Munger")
    print("=" * 55)
    OUTPUT_DIR.mkdir(exist_ok=True)

    if not args.skip_download:
        for key in args.only:
            INVESTORS[key][1]()

    total = sum(1 for _ in OUTPUT_DIR.rglob("*") if _.is_file())
    print("\n" + "=" * 55)
    print("  [DONE] Download phase complete!")
    print(f"  Output dir: {OUTPUT_DIR.resolve()}")
    print(f"  Total files: {total}")
    print("=" * 55)

    drive_url = ""
    if args.gdrive:
        if not _check_gdrive_deps():
            return
        service = get_gdrive_service()
        if service is None:
            return
        _, _, drive_url = upload_all_to_gdrive(service, [INVESTORS[key][0] for key in args.only])

    if args.notebook:
        open_notebooklm(drive_url)


if __name__ == "__main__":
    main()
