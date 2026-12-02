# `investors` — 六位投資人股東信批次下載

批次下載 Buffett、Howard Marks、Bill Ackman、Larry Fink、Jamie Dimon、Charlie Munger 的年度股東信／備忘錄，附 Google Drive 上傳與 NotebookLM 開啟整合。

## 涵蓋投資人

| # | Investor | Source | Coverage |
|---|---|---|---|
| 1 | **Warren Buffett** | Berkshire Hathaway | 1977 – 2025 |
| 2 | **Howard Marks** | Oaktree Capital | 1990 – present（完整合輯 + 個別 memo） |
| 3 | **Bill Ackman** | Pershing Square Holdings | 2015 – 2025 |
| 4 | **Larry Fink** | BlackRock | 2012 – 2024（CEO 信 + Annual Reports） |
| 5 | **Jamie Dimon** | JPMorgan Chase | 2006 – 2024 |
| 6 | **Charlie Munger** | Daily Journal Corporation（SEC EDGAR 10-K） | 2002 – 2025（24 份 10-K，含 Munger 任 Chairman 全期，並含 2023 對 Munger 的 tribute） |

## 安裝

```bash
pip install requests beautifulsoup4 tqdm

# 選用：--gdrive 才需要
pip install google-api-python-client google-auth-oauthlib
```

## 使用方式

```bash
# 純下載
python -m shareholder_letters investors

# 下載 + 上傳 Google Drive
python -m shareholder_letters investors --gdrive

# 下載 + Google Drive + 開啟 NotebookLM
python -m shareholder_letters investors --gdrive --notebook

# 跳過下載，僅上傳已存在檔案
python -m shareholder_letters investors --skip-download --gdrive

# 只處理指定投資人（下載與上傳都只做這幾位），例如只要波克夏
python -m shareholder_letters investors --only buffett --gdrive
python -m shareholder_letters investors --only buffett,munger
```

`--only` 可用的名稱：`buffett`（別名 `berkshire`）、`marks`、`ackman`、`fink`、`dimon`、`munger`，以逗號分隔。

> 只要波克夏的信、而且想**自動**加進 NotebookLM？改用專用的
> [`berkshire` 子指令](berkshire.md)，它透過官方 API 直接建立筆記本並上傳。

## 輸出結構

```
investor_letters/
├── 01_warren_buffett/    # 1977-2025 (HTML + PDF)
├── 02_howard_marks/      # 完整合輯 + 個別 memo
├── 03_bill_ackman/       # Annual Reports 2015-2025
├── 04_larry_fink/        # CEO Letters 2018-2024 + Annual Reports 2012-2023
├── 05_jamie_dimon/       # CEO Letters 2018-2024 + Annual Reports 2006-2017
└── 06_charlie_munger/    # Daily Journal 10-K filings, 2002-2025（含 Munger 親簽 Chairman's Letter）
```

## Google Drive Integration

### 一次性設定

1. 進 [Google Cloud Console](https://console.cloud.google.com/)
2. 建專案 → **APIs & Services** → 啟用 **Google Drive API**
3. **Credentials** → 建 **OAuth client ID** → Desktop app → 下載 JSON
4. 把下載到的檔案改名為 `credentials.json`，放在腳本旁邊

### 第一次執行

```bash
python -m shareholder_letters investors --gdrive
```

瀏覽器會跳出授權頁。授權後會在當前目錄產生 `gdrive_token.pickle`，之後不必再授權。

檔案會上傳到 Google Drive 中名為 `InvestorLetters` 的資料夾，依投資人分子目錄。

> ⚠️ `credentials.json` 與 `gdrive_token.pickle` 已在 `.gitignore`，**永遠不要 commit**。

## NotebookLM Integration

Google 已推出官方的 Gemini Notebook API（NotebookLM 改名後的產品），但它目前**不接受 Google Drive 連結**當來源，
所以經由 Drive 的這條路仍要手動 import。波克夏的信可用 [`berkshire --notebook`](berkshire.md) 全自動完成；
其他投資人的檔案請照下列步驟：

1. 開 [NotebookLM](https://notebooklm.google.com/)
2. 點 **+ New Notebook**
3. 點 **Add Sources** → **Google Drive**
4. 選 `InvestorLetters/` 中對應的投資人子資料夾

**建議的 notebook 切分方式**（NotebookLM 上限 50 sources / notebook）：

| Notebook | Sources |
|---|---|
| Buffett Letters 1977–2025 | `01_warren_buffett/` |
| Howard Marks Memos | `02_howard_marks/` |
| Ackman + Fink Letters | `03_bill_ackman/` + `04_larry_fink/` |
| Dimon + Munger Letters | `05_jamie_dimon/` + `06_charlie_munger/` |

`--notebook` 旗標會印出 Drive 資料夾連結並自動開啟 NotebookLM。

## 備註

- 每次 request 之間有 1 秒延遲，尊重來源伺服器
- 重複執行會安全跳過已下載檔案
