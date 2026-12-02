# Berkshire Hathaway Shareholder Letters Downloader

[English](README.md) | **繁體中文**

> 把波克夏歷年股東信（1977 – 最新）從官網下載到**自己的電腦**。不需要任何帳號，也不用登入。

> 📌 **本 repo 只有程式碼，不含任何股東信內容。** 信件由你在自己的電腦上從官方來源下載，詳見[著作權聲明](#著作權聲明)。

---

## 安裝

```bash
git clone https://github.com/Gary-Lu-super/investor-letters-downloader.git
cd investor-letters-downloader

# 建議使用虛擬環境
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\activate            # Windows PowerShell

pip install -e .
```

需要 Python 3.9 以上。

---

## 使用方式

```bash
python -m shareholder_letters
```

就這樣。全部信件會存到 `data/berkshire/`（約 11 MB），不會上傳到任何地方。

```bash
# 指定資料夾
python -m shareholder_letters --out ~/Documents/berkshire-letters

# 只要某個區間
python -m shareholder_letters --start-year 2000 --end-year 2024
```

重複執行會跳過已下載的檔案，所以每年只要再跑一次，就會補上新出的那封信。

---

## 輸出結構

```
data/berkshire/               # 已 gitignore
├── original/                 # 官網原檔
│   ├── 1977_berkshire_letter.html
│   ├── ...
│   ├── 1998_berkshire_letter.pdf
│   └── ...
└── text/                     # 1977–1997 的純文字版
    ├── 1977_berkshire_letter.txt
    └── ...
```

| 年份 | 官網格式 | 本機檔案 |
|---|---|---|
| 1977 – 1997 | HTML | `original/*.html`，另外轉一份好讀、好搜尋的 `text/*.txt` |
| 1998 – 最新 | PDF | `original/*.pdf` |

來源：<https://www.berkshirehathaway.com/letters/letters.html>

---

## 參數

| 參數 | 說明 |
|---|---|
| `--out DIR` | 下載資料夾（預設 `data/berkshire`） |
| `--start-year` / `--end-year` | 年份區間（預設 1977 – 最新） |
| `--skip-download` | 不連官網，只使用已下載的檔案 |

完整清單：`python -m shareholder_letters --help`

---

## 想放進 NotebookLM 之類的工具

本程式只負責下載。想在 NotebookLM 這類工具裡研讀這些信，請在該工具自己的上傳畫面手動加入本機檔案：

- `original/` 裡的 PDF（1998 – 最新）
- `text/` 裡的純文字檔（1977 – 1997）。請用這些，不要用 HTML 原檔，這類工具通常不收 HTML

放了這些信的筆記本請保持私人。

---

## 著作權聲明

**本 repo 只包含程式碼與說明文件，不包含、也不散布任何股東信的內容。**

- 股東信的著作權屬於原作者與 Berkshire Hathaway（官網即註明股東信包含受著作權保護的素材）。
  本專案的 MIT 授權**只適用於程式碼**，不及於任何下載得到的文件。
- 程式只是幫你從**官方公開來源**把信件抓到**自己的電腦**，供個人閱讀與研究。
- 請勿把下載的檔案 commit 進 repo、放上公開網路，或以其他方式再散布。
- 下載資料（`data/`，以及 `*.pdf`、`*.html`、`*.txt` 等格式）已被 `.gitignore` 排除；
  `tests/test_repo_clean.py` 會檢查 git 追蹤的檔案中沒有信件類檔案、憑證或異常大的檔案。送 PR 前請跑一次 `pytest`。
- 如果你是權利人並認為本專案有不妥之處，請開 issue 告知。

---

## 開發與測試

```bash
pip install -e ".[dev]"
pytest
```

測試全部離線執行，使用人造的假資料，不含任何真實信件文字。

## 專案結構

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
│       └── fetch_berkshire.py      # 下載程式
├── tests/                          # 離線測試 + repo 內容檢查
└── data/                           # gitignored — 下載資料落腳處
```

## 注意事項

- 下載只走官方公開頁面，每次 request 之間有 1 秒延遲。
- 程式以自己的名稱 `shareholder-letters/<版本>` 向官網識別，不偽裝成瀏覽器。
- 下載採「先寫暫存檔再改名」，中斷不會留下殘缺檔案；PDF 會檢查檔頭、HTML 會檢查是否為信件頁面，避免把錯誤頁存成信件。
- 1998–2002 的 PDF 檔名不規則（例如 `final1999pdf.pdf`），程式已內建對照表。
- 最新一年預設為「去年」（N 年度的信在 N+1 年初發布）；官網尚未發布時會顯示 `not published yet`，不算失敗。

## License

MIT（僅程式碼）— 詳見 [LICENSE](LICENSE)。
