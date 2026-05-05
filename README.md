# Shareholder Letters Archive

> 一站式下載傳奇投資人股東信／備忘錄與相關媒體素材的 Python 工具集。

收錄三組腳本，整合在同一個套件 `shareholder_letters` 底下：

| 子指令 | 來源 | 涵蓋區間 | 對應腳本 |
|---|---|---|---|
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

### 統一 CLI

```bash
# JPM Dimon 股東信（PDF + 純文字 + Markdown + manifest）
python -m shareholder_letters jpm-dimon --out data/jpm_dimon

# 六位投資人股東信批次下載
python -m shareholder_letters investors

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
python src/shareholder_letters/fetch_jpm_dimon.py --out data/jpm_dimon
python src/shareholder_letters/fetch_investor_letters.py --gdrive
python src/shareholder_letters/fetch_dimon_youtube.py --out data/dimon_youtube
```

---

## 輸出結構

所有下載資料預設會落在 `data/` 底下（已 gitignore）。各子指令的詳細輸出格式請見：

- [docs/jpm_dimon.md](docs/jpm_dimon.md) — Dimon 股東信（PDF / TXT / MD / manifest）
- [docs/investor_letters.md](docs/investor_letters.md) — 六位投資人合輯 + Google Drive / NotebookLM 整合
- [docs/dimon_youtube.md](docs/dimon_youtube.md) — YouTube metadata 與字幕擷取

---

## Google Drive ＋ NotebookLM 整合（選用）

`investors` 子指令可選擇把下載結果上傳到 Google Drive，並開啟 NotebookLM：

```bash
python -m shareholder_letters investors --gdrive --notebook
```

設定步驟、credentials 檔位置、NotebookLM 推薦的 notebook 切分方式，請見 [docs/investor_letters.md](docs/investor_letters.md#google-drive-integration)。

> ⚠️ `credentials.json` 與 `gdrive_token.pickle` 已在 `.gitignore`，**永遠不要 commit**。

---

## 為何下載資料不在 Git 裡

各家股東信總和約 400 MB+，且大多為 PDF。GitHub 對單檔 / 單 repo 都有大小限制，且這些 PDF 來源可由腳本完整重生。所以 repo 只保留：

- ✅ Python 原始碼
- ✅ 文件與使用說明
- ✅ `requirements.txt` / `pyproject.toml`
- ❌ 下載得到的 PDF / HTML / 大型 manifest（透過 `.gitignore` 排除）

第一次 clone 完，跑一次對應子指令即可重建本地資料。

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
│       ├── fetch_jpm_dimon.py
│       ├── fetch_investor_letters.py
│       └── fetch_dimon_youtube.py
├── docs/
│   ├── jpm_dimon.md
│   ├── investor_letters.md
│   └── dimon_youtube.md
└── data/                           # gitignored — 下載資料落腳處
```

---

## 注意事項

- 下載皆走官方公開頁面，請尊重來源伺服器（腳本內建 1 秒延遲）。
- 重複執行會自動略過已下載檔案。
- 2005 年 JPM 年報含 William B. Harrison Jr. 與 Jamie Dimon 兩封信，腳本會自動裁切到 Dimon 段落。

## License

MIT — 詳見 [LICENSE](LICENSE)。
