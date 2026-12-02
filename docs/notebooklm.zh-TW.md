# 選用功能：把信加進 Gemini Notebook（NotebookLM）

[English](notebooklm.md) | **繁體中文**

這是**選用**功能。只想把信下載到自己電腦的話不需要讀這份文件，照 [README](../README.zh-TW.md) 執行
`python -m shareholder_letters` 即可。

加上 `--notebook` 後，程式會在下載完成後，透過 Google 官方的 **Gemini Notebook API**
（NotebookLM 改名後的產品）自動建立筆記本，並把本機的每一封信加成來源。

> ⚠️ **著作權**：信件的著作權屬於原作者。放了這些信的筆記本請保持私人，不要公開分享。

## 安裝

```bash
pip install -e ".[notebook]"      # 或 pip install google-auth-oauthlib
```

## 使用方式

```bash
# 下載到本機，再加進筆記本
python -m shareholder_letters --notebook

# 已下載過，只同步到筆記本（不連波克夏官網）
python -m shareholder_letters --skip-download --notebook

# 只加某個區間
python -m shareholder_letters --start-year 2000 --end-year 2024 --notebook
```

| 參數 | 說明 |
|---|---|
| `--notebook` | 啟用本功能 |
| `--notebook-title TITLE` | 要沿用或建立的筆記本名稱（預設 `Berkshire Hathaway Shareholder Letters`） |
| `--notebook-id notebooks/<id>` | 指定加進某一本既有筆記本 |
| `--client-secret PATH` | OAuth client JSON（預設找 `./client_secret.json`、`./credentials.json`） |
| `--token-cache PATH` | OAuth token 快取位置（預設 `~/.config/shareholder-letters/notebook_token.json`，在 repo 之外） |
| `--project ID` | 用 gcloud 憑證時必填的 Google Cloud 專案（或設環境變數 `GOOGLE_CLOUD_PROJECT`） |
| `--no-wait` | 上傳後不等筆記本處理完成 |
| `--open` | 完成後開啟瀏覽器 |

## 授權設定（只需做一次）

### 前置條件

- **個人 Google 帳號**。API 目前是 Public Preview，Google Workspace 帳號會得到
  `403 WORKSPACE_ACCOUNT_NOT_SUPPORTED`。
- 該帳號要先到 <https://notebook.google.com> **登入過一次**，否則建立筆記本會得到 `404 Account not found`。
- 一個 Google Cloud 專案（用來啟用 API；預覽期間 API 免費）。

### 方式 A：OAuth client（建議）

1. 到 [Google Cloud Console](https://console.cloud.google.com/) 建立或選一個專案
2. 啟用 **Gemini Notebook API**（`notebook.googleapis.com`）
3. **Google Auth Platform → Data Access**，加入 scope `https://www.googleapis.com/auth/notebook`
4. **Google Auth Platform → Audience → Test users**，加入你自己的 Google 帳號（原因見下方說明）
5. **Clients → Create client → Desktop app**，下載 JSON，存成 `client_secret.json` 放在執行指令的目錄
6. 執行：

   ```bash
   python -m shareholder_letters --notebook
   ```

   第一次會開瀏覽器請你授權，之後 token 會快取在 `~/.config/shareholder-letters/`。

> **關於「Testing」狀態。** 個人帳號新建的 OAuth 應用程式，對象類型是 *External*、發布狀態是 *Testing*。在 Testing 狀態下：
>
> - 只有列在 **Test users** 裡的帳號可以登入。跳過步驟 4 的話，Google 會擋下登入。
> - Google 會在同意授權的 **7 天**後讓授權失效。失效時程式會自動再開一次瀏覽器讓你重新登入。
>
> 不想每週登入一次的話，可以把應用程式發布（**Audience → Publish app**，狀態變成 *In production*）。之後登入時 Google 可能會顯示「未經驗證的應用程式」警告，對個人自用的工具來說是正常的。

### 方式 B：gcloud

```bash
gcloud services enable notebook.googleapis.com --project=PROJECT_ID
gcloud auth application-default login \
  --scopes=https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/notebook

python -m shareholder_letters --notebook --project PROJECT_ID
```

### 方式 C：直接給 access token

```bash
export NOTEBOOK_ACCESS_TOKEN=$(gcloud auth application-default print-access-token)
export GOOGLE_CLOUD_PROJECT=PROJECT_ID
python -m shareholder_letters --notebook
```

> ⚠️ `client_secret.json`、`credentials.json` 與任何 token 檔都已在 `.gitignore`，**永遠不要 commit**。

## 同步行為

- 找到同名且屬於你的筆記本就沿用，否則新建。
- 每封信是一個來源，名稱為 `<年> Berkshire Hathaway Shareholder Letter`。
- 1998 年後上傳 PDF 原檔；1977–1997 上傳 `text/` 裡的純文字版（API 不收 HTML）。
- **可安全重跑**：筆記本裡已有同名來源就跳過，只補缺的（例如每年新出的那一封）。
  之前處理失敗（`FAILED`）的來源會重新上傳。
- 上傳會自動控速（API 限制每位使用者每分鐘 20 個來源），遇到 `429` 會依伺服器指示等待後重試。
- 重試後 API 仍回 `429` 時，程式會停止，不會把剩下的每封信都試一遍。筆記本的來源數達到上限時也是這種回應。
- 上傳途中若登入或權限失效，程式會停止，並照樣回報已加入的數量與還沒嘗試的封數。重跑會從中斷處接續。
- 上傳後會等到每個來源變成 `ACTIVE`／`FAILED` 再回報結果。
- 完成後到 <https://notebook.google.com> 開啟該筆記本即可提問。

## 限制

| 項目 | 說明 |
|---|---|
| 來源數量 | 免費帳號每本筆記本 **50 個來源**（Plus 100、Pro 300、Ultra 600）。1977–2025 共 49 封，剛好放得下；超過時用 `--start-year` 縮小範圍或升級方案。 |
| 無法刪除 | API 目前不能刪除筆記本或來源，處理失敗的來源要到網頁上手動移除。 |
| 預覽版 | API 仍在 Public Preview，規格可能調整。 |

官方文件：[Gemini Notebook API](https://developers.google.com/notebook/docs) ·
[Authentication](https://developers.google.com/notebook/docs/authentication) ·
[Sources](https://developers.google.com/notebook/docs/sources) ·
[Rate limits and quotas](https://developers.google.com/notebook/docs/rate-limits)
