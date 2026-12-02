# `berkshire` — 波克夏股東信 → Gemini Notebook（NotebookLM）

只處理 **Berkshire Hathaway 股東信**（1977 – 最新）：從官網下載到本機，並透過 Google 官方的
**Gemini Notebook API**（NotebookLM 改名後的產品）自動建立筆記本、把每一年的信加成來源。

> ⚠️ **著作權**：股東信的著作權屬於原作者／Berkshire Hathaway。本工具只是幫你從官網抓到**自己的電腦**
> 做個人研究，不轉載、不散布。下載資料夾已被 `.gitignore` 排除，**不要 commit、不要公開分享下載的檔案，
> 也不要把放了這些信的筆記本公開分享**。

## 來源與格式

來源：<https://www.berkshirehathaway.com/letters/letters.html>

| 年份 | 官網格式 | 下載後 | 加進筆記本的檔案 |
|---|---|---|---|
| 1977 – 1997 | HTML | `original/<年>_berkshire_letter.html` | 轉成純文字的 `text/<年>_berkshire_letter.txt`（API 不收 HTML） |
| 1998 – 最新 | PDF | `original/<年>_berkshire_letter.pdf` | PDF 原檔 |

1998–2002 的 PDF 檔名不規則（例如 `final1999pdf.pdf`），腳本已內建對照表。
最新一年預設為「去年」（N 年度的信在 N+1 年初發布）；若官網尚未發布會顯示 `not published yet`，不算失敗。

## 安裝

```bash
pip install requests beautifulsoup4

# 只有 --notebook 需要
pip install google-auth-oauthlib
```

## 使用方式

```bash
# 只下載（預設輸出到 data/berkshire/）
python -m shareholder_letters berkshire

# 下載 + 加進 Gemini Notebook（NotebookLM）
python -m shareholder_letters berkshire --notebook

# 已下載過，只同步到筆記本
python -m shareholder_letters berkshire --skip-download --notebook

# 只要某個區間
python -m shareholder_letters berkshire --start-year 2000 --end-year 2024 --notebook
```

| 參數 | 說明 |
|---|---|
| `--out DIR` | 下載資料夾（預設 `data/berkshire`） |
| `--start-year` / `--end-year` | 年份區間（預設 1977 – 最新） |
| `--skip-download` | 不連官網，只用已下載的檔案 |
| `--notebook` | 把信加進筆記本 |
| `--notebook-title TITLE` | 要沿用或建立的筆記本名稱（預設 `Berkshire Hathaway Shareholder Letters`） |
| `--notebook-id notebooks/<id>` | 指定加進某一本既有筆記本 |
| `--client-secret PATH` | OAuth client JSON（預設找 `./client_secret.json`、`./credentials.json`） |
| `--token-cache PATH` | OAuth token 快取位置（預設 `~/.config/shareholder-letters/notebook_token.json`，在 repo 之外） |
| `--project ID` | 用 gcloud 憑證時必填的 Google Cloud 專案（或設環境變數 `GOOGLE_CLOUD_PROJECT`） |
| `--no-wait` | 上傳後不等筆記本處理完成 |
| `--open` | 完成後開啟瀏覽器 |

## 輸出結構

```
data/berkshire/               # 已 gitignore
├── original/                 # 官網原檔（1977–1997 HTML、1998– PDF）
└── text/                     # 1977–1997 轉出的純文字（給筆記本用）
```

重複執行會跳過已下載的檔案，不會再連官網。

## 連結 Gemini Notebook（NotebookLM）

### 前置條件

- **個人 Google 帳號**。API 目前是 Public Preview，Google Workspace 帳號會得到
  `403 WORKSPACE_ACCOUNT_NOT_SUPPORTED`。
- 該帳號要先到 <https://notebook.google.com> **登入過一次**，否則建立筆記本會得到 `404 Account not found`。
- 一個 Google Cloud 專案（用來啟用 API；預覽期間 API 免費）。

### 方式 A：OAuth client（建議）

1. 到 [Google Cloud Console](https://console.cloud.google.com/) 建立或選一個專案
2. 啟用 **Gemini Notebook API**（`notebook.googleapis.com`）
3. **Google Auth Platform → Data Access**，加入 scope `https://www.googleapis.com/auth/notebook`
4. **Clients → Create client → Desktop app**，下載 JSON，存成 `client_secret.json` 放在執行指令的目錄
5. 執行：

   ```bash
   python -m shareholder_letters berkshire --notebook
   ```

   第一次會開瀏覽器請你授權，之後 token 會快取在 `~/.config/shareholder-letters/`，不用再授權。

### 方式 B：gcloud

```bash
gcloud services enable notebook.googleapis.com --project=PROJECT_ID
gcloud auth application-default login \
  --scopes=https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/notebook

python -m shareholder_letters berkshire --notebook --project PROJECT_ID
```

### 方式 C：直接給 access token

```bash
export NOTEBOOK_ACCESS_TOKEN=$(gcloud auth application-default print-access-token)
export GOOGLE_CLOUD_PROJECT=PROJECT_ID
python -m shareholder_letters berkshire --notebook
```

> ⚠️ `client_secret.json`、`credentials.json` 與任何 token 檔都已在 `.gitignore`，**永遠不要 commit**。

### 同步行為

- 找到同名且屬於你的筆記本就沿用，否則新建。
- 每封信是一個來源，名稱為 `<年> Berkshire Hathaway Shareholder Letter`。
- **可安全重跑**：筆記本裡已有同名來源就跳過，只補缺的（例如每年新出的那一封）。
  之前處理失敗（`FAILED`）的來源會重新上傳。
- 上傳會自動控速（API 限制每位使用者每分鐘 20 個來源），遇到 `429` 會依伺服器指示等待後重試。
- 上傳後會等到每個來源變成 `ACTIVE`／`FAILED` 再回報結果。
- 完成後到 <https://notebook.google.com> 開啟該筆記本即可提問。

### 限制

| 項目 | 說明 |
|---|---|
| 來源數量 | 免費帳號每本筆記本 **50 個來源**（Plus 100、Pro 300、Ultra 600）。1977–2025 共 49 封，剛好放得下；超過時用 `--start-year` 縮小範圍或升級方案。 |
| 無法刪除 | API 目前不能刪除筆記本或來源，處理失敗的來源要到網頁上手動移除。 |
| 不能用 Drive 連結 | API 目前不接受 Google Drive／Google Docs 連結當來源，所以本工具直接上傳檔案，不需要先傳到 Drive。 |
| 預覽版 | API 仍在 Public Preview，規格可能調整。 |

官方文件：[Gemini Notebook API](https://developers.google.com/notebook/docs) ·
[Authentication](https://developers.google.com/notebook/docs/authentication) ·
[Sources](https://developers.google.com/notebook/docs/sources) ·
[Rate limits and quotas](https://developers.google.com/notebook/docs/rate-limits)

## 只想把波克夏的信傳到 Google Drive？

用 `investors` 子指令加 `--only`：

```bash
python -m shareholder_letters investors --only buffett --gdrive
```

詳見 [investor_letters.md](investor_letters.md#google-drive-integration)。

## 備註

- 每次對官網的 request 之間有 1 秒延遲。
- 官網防火牆會擋掉含 `python-requests` 的 User-Agent，腳本以自己的名稱 `shareholder-letters/<版本>` 識別，不偽裝成瀏覽器。
- 下載採「先寫暫存檔再改名」，中斷不會留下殘缺檔案；PDF 會檢查檔頭，避免把錯誤頁存成 PDF。
