# `jpm-dimon` — JPMorgan Chase Dimon 股東信

下載 Jamie Dimon 在 JPMorgan Chase 歷年股東信，並轉成純文字 / Markdown 格式，附 manifest（CSV + JSON）。

## 來源

[https://www.jpmorganchase.com/ir/annual-report](https://www.jpmorganchase.com/ir/annual-report)

涵蓋年份：2005 – 至今

## 使用方式

```bash
# 預設輸出到當前目錄
python -m shareholder_letters jpm-dimon

# 指定輸出目錄與起始年份
python -m shareholder_letters jpm-dimon --out data/jpm_dimon --start-year 2010
```

## 輸出結構

```
<out>/
├── pdf/                                       # 原始 PDF
│   ├── 2005_jpmorgan_chase_dimon_shareholder_letter.pdf
│   └── ...
├── txt/                                       # 萃取後純文字
│   └── 2005_jpmorgan_chase_dimon_shareholder_letter.txt
├── markdown/by_year/                          # Markdown 包裝
│   └── 2005_jpmorgan_chase_dimon_shareholder_letter.md
├── combined/
│   └── all_jpmorgan_chase_dimon_shareholder_letters.md
└── metadata/
    ├── manifest.csv                           # 來源 URL / 檔案大小 / sha256 / 字數
    └── manifest.json
```

## 相依套件

PDF 萃取會優先使用 `PyMuPDF`，沒裝就 fallback 到 `pypdf`：

```bash
pip install pymupdf pypdf
```

## 備註

- 2005 年 PDF 同時含 William B. Harrison Jr. 與 Jamie Dimon 兩封信，腳本會自動裁切到 Dimon 段落。
- 重複執行會跳過已下載檔案（依 sha256 比對）。
