# セキュリティニュース要約の自動CSV化

## 目的
IPAなどが公開するセキュリティ関連ニュース（営業秘密漏洩、内部不正、サイバー攻撃など）を取得しGeminiに要約させた後、.txtファイルで保存しCSVにリスト化することでニュースの比較ができるようになる。また、今回はログインが必要なサイトの情報収集の場合のコードとなる。
(※一応特定のサイト用のため個人保存利用を想定している)

## ディレクトリ構成
プロジェクトフォルダを"News-get"とする場合以下のようになる。
```
/News-get/
├── files/                  # 日次で取得したニュース本文（.txt）
│    └── YYYY-MM-DD_<<記事タイトル>>txt
├── /csv/
│    └── summary_20250829.csv    # 自動生成されたCSV（UTF-8 BOM + CRLF）
├── csv_create.py     #filesに格納されている.txtファイルを読み込んでcsv作成する
└── main.py           # RSS取得・差分抽出スクリプト
```

## 必要な環境変数
```bash
GOOGLE_API_KEY="<<Gemini API Key(Google AI Studioから取得)>>"
MYNAVI_LOGIN_URL="<<ニュースサイトへログインするURL>>"
MYNAVI_USERNAME="<<ニュースサイトにログインするユーザ名>>"
MYNAVI_PASSWORD="<<上記パスワード>>"
RSS_FEED_URL="<<RSSのサイト>>"
```

## 必要なPython環境
```bash
pip install lxml --break-system-packages
pip install feedparser --break-system-packages
pip install google-genai --break-system-packages
```

## ファイル構造の前提
各 `.txt` ファイルは以下のような構造を持つ：
```
## 1. 概要:
（3行程度の要約）

## 2. 詳細:
* 箇条書きで記載

## 3. 対策:
* 脆弱性や漏洩対策（なければ空欄）

## 4. アナリストとしての知見:
* 分析的な視点

### 5. URL:
https://example.com/...
```

## 出力仕様
- ファイル名：`summary_YYYYMMDD.csv`
- 文字コード：UTF-8（BOM付き）→ Excel互換
- 改行コード：CRLF（Windows標準）
- フィールド：すべて `"..."` で囲み、改行・カンマを安全に処理

