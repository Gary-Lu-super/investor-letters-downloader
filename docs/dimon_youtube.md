# `dimon-youtube` — Jamie Dimon 2026 YouTube 影片

收集 2026 年 YouTube 上含 Jamie Dimon 的公開影片 metadata，並在有公開字幕／逐字稿時擷取為純文字與 Markdown。

> 本工具**不下載影片或音訊**，僅蒐集 metadata 與公開字幕。

## 使用方式

```bash
# 預設行為：先用 seed 清單，再做 YouTube 搜尋擴充
python -m shareholder_letters dimon-youtube --out data/dimon_youtube

# 只用內建 seed 清單，不再去 YouTube 搜尋
python -m shareholder_letters dimon-youtube --no-search
```

## 輸出結構

```
<out>/
├── metadata/                 # 每支影片的 JSON metadata
├── transcripts/              # 字幕純文字
└── combined/                 # 整併後的 Markdown
```

## 內建 seed 影片

腳本內建一份 2026-05-04 整理的 seed URL 清單，包括：

- U.S. Chamber, State of American Business 2026
- David Rubenstein Show
- WEF 2026 Davos
- CBS extended interview
- NPR Newsmakers
- Quartz / Focused Compounding 年度信回顧

## 內建搜尋關鍵字

```
Jamie Dimon 2026 speech
Jamie Dimon 2026 interview
Jamie Dimon 2026 Axios Show
Jamie Dimon 2026 NPR Newsmakers
Jamie Dimon 2026 Norges Bank Investment Management
Jamie Dimon 2026 State of American Business
Jamie Dimon 2026 Davos
```

需要客製化請直接編輯 `src/shareholder_letters/fetch_dimon_youtube.py` 內的 `SEED_VIDEO_URLS` 與 `SEARCH_QUERIES`。
