# Shareholder Letters Archive

> 一站式下載傳奇投資人股東信／備忘錄與相關媒體素材的 Python 工具集。

> 📌 **本 repo 只有程式碼，不含任何股東信內容。** 信件由你在自己的電腦上從官方來源下載，詳見[著作權聲明](#著作權聲明)。

收錄四組腳本，整合在同一個套件 `shareholder_letters` 底下：

| 子指令 | 來源 | 涵蓋區間 | 對應腳本 |
|---|---|---|---|
| `berkshire` | Berkshire Hathaway 官網，可經官方 API 自動加進 Gemini Notebook（NotebookLM） | 1977 – 至今 | `src/shareholder_letters/fetch_berkshire.py` |
| `jpm-dimon` | JPMorgan Chase 官方年報 | 2005 – 至今 | `src/shareholder_letters/fetch_jpm_dimon.py` |
| `investors` | Buffett / Marks / Ackman / Fink / Dimon / Munger 官方頁面 | 各家不同（見下表） | `src/shareholder_letters/fetch_investor_letters.py` |
| `dimon-youtube` | YouTube 公開字幕／逐字稿 | 2026 年 Jamie Dimon 公開影片 | `src/shareholder_letters/fetch_dimon_youtube.py` |

`investors` 子指令涵蓋：

| # | Investor | Source | Coverage |
|---|---|---|---|
| 1 | **Warren Buffett** | Berkshire Hathaway | 1977 – 2025 |
| 2 | **Howard Marks** | Oaktree Capital | 1990 – present（完整合輯 + 個別 memo） |
| 3 | **Bill Ackman** | Pershing Square Holdings | 2015 – 2025 |
| 4 | **Larry Fink** | BlackRock | 2012 – 2024 |
| 5 | **Jamie Dimon** | JPMorgan Chase | 2006 – 2024 |
| 6 | **Charlie Munger** | Daily Journal Corporation（SEC EDGAR 10-K） | 2002 – 2025（24 份 10-K，含 Munger 任 Chairman 全期） |

---

## 安裝

```bash
git clone https://github.com/<your-account>/shareholder-letters.git
cd shareholder-letters

# 建議使用虛擬環境
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\activate            # Windows PowerShell

pip install -r requirements.txt
```

或者以 editable 模式安裝（會註冊 `shareholder-letters` 命令）：

```bash
pip install -e ".[all]"
```

---

## 使用方式

### 波克夏股東信 → NotebookLM（最常用）

```bash
# 只下載波克夏股東信（1977 – 最新）
python -m shareholder_letters berkshire

# 下載並透過官方 Gemini Notebook API 自動建立筆記本、加入全部信件
python -m shareholder_letters berkshire --notebook
```

第一次使用 `--notebook` 前需要做一次 Google 授權設定（約 5 分鐘），步驟見 [docs/berkshire.md](docs/berkshire.md#連結-gemini-notebooknotebooklm)。

### 統一 CLI

```bash
# JPM Dimon 股東信（PDF + 純文字 + Markdown + manifest）
python -m shareholder_letters jpm-dimon --out data/jpm_dimon

# 六位投資人股東信批次下載
python -m shareholder_letters investors

# 只處理其中幾位（下載與 Drive 上傳都只做這幾位）
python -m shareholder_letters investors --only buffett --gdrive

# Jamie Dimon 2026 年 YouTube 影片字幕
python -m shareholder_letters dimon-youtube --out data/dimon_youtube
```

任何子指令加上 `--help` 可看完整參數：

```bash
python -m shareholder_letters jpm-dimon --help
```

### 直接執行單一腳本

也可以略過 CLI dispatcher 直接執行：

```bash
python src/shareholder_letters/fetch_berkshire.py --notebook
python src/shareholder_letters/fetch_jpm_dimon.py --out data/jpm_dimon
python src/shareholder_letters/fetch_investor_letters.py --gdrive
python src/shareholder_letters/fetch_dimon_youtube.py --out data/dimon_youtube
```

---

## 輸出結構

所有下載資料預設會落在 `data/` 底下（已 gitignore）。各子指令的詳細輸出格式請見：

- [docs/berkshire.md](docs/berkshire.md) — 波克夏股東信 + Gemini Notebook（NotebookLM）官方 API 整合
- [docs/jpm_dimon.md](docs/jpm_dimon.md) — Dimon 股東信（PDF / TXT / MD / manifest）
- [docs/investor_letters.md](docs/investor_letters.md) — 六位投資人合輯 + Google Drive / NotebookLM 整合
- [docs/dimon_youtube.md](docs/dimon_youtube.md) — YouTube metadata 與字幕擷取

---

## NotebookLM ／ Google Drive 整合（選用）

| 想做的事 | 指令 | 方式 |
|---|---|---|
| 波克夏的信自動進 NotebookLM | `berkshire --notebook` | 官方 Gemini Notebook API，自動建立筆記本並上傳，可重跑補新年份 |
| 只把波克夏的信傳到 Google Drive | `investors --only buffett --gdrive` | Google Drive API |
| 全部投資人傳到 Drive 再手動匯入 NotebookLM | `investors --gdrive --notebook` | Drive API + 手動匯入（官方 API 尚不接受 Drive 連結） |

設定步驟請見 [docs/berkshire.md](docs/berkshire.md#連結-gemini-notebooknotebooklm) 與 [docs/investor_letters.md](docs/investor_letters.md#google-drive-integration)。

> ⚠️ `client_secret.json`、`credentials.json`、`gdrive_token.pickle` 與各種 token 檔都已在 `.gitignore`，**永遠不要 commit**。

---

## 著作權聲明

**本 repo 只包含程式碼與說明文件，不包含、也不散布任何股東信、備忘錄、年報或逐字稿的內容。**

- 股東信等文件的著作權屬於各自的作者與公司（例如 Berkshire Hathaway 官網即註明股東信包含受著作權保護的素材）。
  本專案的 MIT 授權**只適用於程式碼**，不及於任何下載得到的文件。
- 腳本只是幫你從**官方公開來源**把文件抓到**自己的電腦**，供個人閱讀與研究。
- 請勿把下載的檔案 commit 進 repo、放上公開網路，或以其他方式再散布；放了這些文件的雲端資料夾或筆記本也請保持私人。
- 下載資料（`data/`、各輸出資料夾，以及 `*.pdf`、`*.html`、`*.txt` 等格式）與所有憑證檔都已被 `.gitignore` 排除；
  `tests/test_repo_clean.py` 會檢查 git 追蹤的檔案中沒有信件類檔案、憑證或異常大的檔案。送 PR 前請跑一次 `pytest`。
- 各家文件總和約 400 MB+，且都能由腳本從來源重新取得，所以沒有放進 Git 的必要。第一次 clone 完，跑一次對應子指令即可重建本地資料。
- 如果你是權利人並認為本專案有不妥之處，請開 issue 告知。

## 開發與測試

```bash
pip install -e ".[all,dev]"
pytest
```

測試全部離線執行，使用人造的假資料，不含任何真實信件文字。

---

## 專案結構

```
shareholder-letters/
├── README.md
├── LICENSE
├── pyproject.toml
├── requirements.txt
├── .gitignore
├── src/
│   └── shareholder_letters/
│       ├── __init__.py
│       ├── __main__.py             # 統一 CLI dispatcher
│       ├── fetch_berkshire.py      # 波克夏股東信 + Gemini Notebook API
│       ├── fetch_jpm_dimon.py
│       ├── fetch_investor_letters.py
│       └── fetch_dimon_youtube.py
├── docs/
│   ├── berkshire.md
│   ├── jpm_dimon.md
│   ├── investor_letters.md
│   └── dimon_youtube.md
├── tests/                          # 離線測試 + repo 內容檢查
└── data/                           # gitignored — 下載資料落腳處
```

---

## 注意事項

- 下載皆走官方公開頁面，請尊重來源伺服器（腳本內建 1 秒延遲）。
- 重複執行會自動略過已下載檔案。
- 2005 年 JPM 年報含 William B. Harrison Jr. 與 Jamie Dimon 兩封信，腳本會自動裁切到 Dimon 段落。

## License

MIT — 詳見 [LICENSE](LICENSE)。
