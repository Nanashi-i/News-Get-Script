# セキュリティニュース要約の自動CSV化ワークフロー構築メモ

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

## Pythonスクリプト
### HPからデータの取得と保存
```:python:main.py
import requests
import os
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from pathlib import Path
from google import genai
from google.genai import types
import time

# RSSからURL抽出（RDF形式）
def fetch_rdf_urls(feed_url):
    response = requests.get(feed_url)
    soup = BeautifulSoup(response.content, "xml")
    urls = [li["rdf:resource"] for li in soup.find_all("rdf:li")]
    return urls

# 前日との差分を抽出して保存
def save_new_urls_to_txt(urls, prefix="rss_urls_", save_dir="/root/News-get/data/"):
    today = datetime.now().strftime("%Y%m%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
    today_path = Path(save_dir) / f"{prefix}{today}.txt"
    yesterday_path = Path(save_dir) / f"{prefix}{yesterday}.txt"
    
    if yesterday_path.exists():
        with yesterday_path.open("r", encoding="utf-8") as f:
            yesterday_urls = set(line.strip() for line in f if line.strip())
    else:
        yesterday_urls = set()
    
    new_urls = [url for url in urls if url not in yesterday_urls]
    
    with today_path.open("w", encoding="utf-8") as f:
        for url in new_urls:
            f.write(url + "\n")
    
    print(f"{len(new_urls)} 件の新着URLを保存しました → {today_path.name}")

# URLリスト読み込み
def load_urls_from_txt(filepath):
    path = Path(filepath)
    with path.open("r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

# 記事ページからタイトルと本文を抽出
def fetch_article_content(session, url):
    response = session.get(url)
    soup = BeautifulSoup(response.content, "html.parser")
    
    # タイトル抽出
    title_tag = soup.find("h1", class_="articleHeader_title")
    title = title_tag.get_text(strip=True) if title_tag else "[タイトル抽出失敗]"
    
    # 本文抽出
    body_tag = soup.find("div", class_="article-body article_body_tech", id="js-articleBody")
    if body_tag:
        paragraphs = body_tag.find_all("p")
        main_text = "\n".join(p.get_text(strip=True) for p in paragraphs)
    else:
        main_text = "[本文抽出失敗]"
    
    return title, main_text

#gemini問い合わせ
def gemini_text(title,text):
    # Google Generative AI clientの初期化
    client = genai.Client(api_key="AIzaSyDyW-ecfd9ux3wODxSVSSeI574_sAMJ58A")
    prompt = f"""
    あなたはITセキュリティのアナリストです。
    記事の内容をマークダウン形式でまとめてください。
    項目名は必ず以下の4つにしてください。

    1.概要:3行ほどで要約  
    2.詳細:箇条書きで記載  
    3.対策(脆弱性や情報漏洩の内容でなければ不要)  
    4.アナリストとしての知見：箇条書きで記載  

    記事：  
    ##タイトル：{title}  
    ##内容：{text}
    """
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[prompt],  # ← promptを渡す
        config=types.GenerateContentConfig(
            max_output_tokens=8192,  # ← 出力量を増やす
            temperature=0.9,
            tools=[types.Tool(
                google_search=types.GoogleSearchRetrieval()
            )]
        )
    )

    # 複数チャンク対応（念のため）
    return "".join(part.text for part in response.parts)

# ログイン処理
def login_to_site():
    session = requests.Session()
    login_url = "https://news.mynavi.jp/itsearch/member/login"
    payload = {
        "username": "winxp-pen4@hotmail.co.jp",
        "password": "Windows2025&",
        "remember": "1"
    }
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": login_url
    }
    response = session.post(login_url, data=payload, headers=headers)
    
    soup = BeautifulSoup(response.text, "html.parser")
    if soup.find("a", string="お知らせ") or soup.find("div", class_="member-name"):
        print("✅ ログイン成功")
        return session
    else:
        print("⚠️ ログイン状態の判定が必要です")

        # エラーログをファイル出力
        error_dir = Path("/root/News-get/error")
        error_dir.mkdir(parents=True, exist_ok=True)
        error_file = error_dir / f"login_error_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"

        with error_file.open("w", encoding="utf-8") as f:
            f.write("ログイン失敗：判定条件を満たしませんでした。\n")
            f.write("レスポンス内容（一部）：\n")
            f.write(response.text[:1000])  # 長すぎる場合は先頭1000文字だけ

# メイン処理
if __name__ == "__main__":
    feed_url = "https://news.mynavi.jp/rss/techplus/enterprise/security"
    urls = fetch_rdf_urls(feed_url)
    #print(f"取得件数: {len(urls)}")
    save_new_urls_to_txt(urls)

    # 本文取得対象ファイル（今日の日付）
    today_file = f"/root/News-get/data/rss_urls_{datetime.now().strftime('%Y%m%d')}.txt"
    article_urls = load_urls_from_txt(today_file)

    # ログインしてセッション取得
    session = login_to_site()

    # 試しに1件だけ処理
    for url in article_urls[:1]:
        title, main_text = fetch_article_content(session, url)
        # スクレイピングした内容をAIに投入して要約させる
        time.sleep(60)
        answer = gemini_text(title, main_text)
        # ファイル保存処理
        date_str = datetime.now().strftime("%Y-%m-%d")
        #titleに保存できない文字/などを置換
        safe_title = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).strip()
        filename = f"/root/News-get/files/{date_str}_{safe_title}.txt"
        #存在しなかったらディレクトリを作成
        os.makedirs("/root/News-get/files", exist_ok=True)
        #ファイルの書き込み
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"{answer}\n\n###5.URL\n{url}")

        print(f"[保存完了] {filename}")
```
### 保存したデータのCSV保存
```python:csv_create.py
import csv
import re
from datetime import datetime
from pathlib import Path

def clean_field(text):
    """フィールド内の改行や余分な空白を除去"""
    return text.strip().replace("\r\n", " ").replace("\n", " ").replace("\r", " ")

def extract_sections(text):
    """各セクション（##1〜##4, ###5）を抽出して辞書で返す"""
    sections = {
        "概要": "",
        "詳細": "",
        "対策": "",
        "知見": "",
        "URL": ""
    }

    # セクションごとに抽出（##1〜##4, ###5）
    pattern = r"(##\s*1.*?|##\s*2.*?|##\s*3.*?|##\s*4.*?|###\s*5.*?)(?=##|###|$)"
    matches = re.findall(pattern, text, flags=re.DOTALL)

    for match in matches:
        if re.match(r"##\s*1", match):
            sections["概要"] = clean_field(match.split("\n", 1)[-1])
        elif re.match(r"##\s*2", match):
            sections["詳細"] = clean_field(match.split("\n", 1)[-1])
        elif re.match(r"##\s*3", match):
            sections["対策"] = clean_field(match.split("\n", 1)[-1])
        elif re.match(r"##\s*4", match):
            sections["知見"] = clean_field(match.split("\n", 1)[-1])
        elif re.match(r"###\s*5", match):
            sections["URL"] = clean_field(match.split("\n", 1)[-1])

    return sections

def save_to_csv(folder_path=Path("/root/News-get/files/")):
    #指定フォルダ内のtxtファイルをCSVに変換して保存（UTF-8 + CRLF）
    today = datetime.now().strftime("%Y-%m-%d")
    csv_filename = f"summary_{datetime.now().strftime('%Y%m%d')}.csv"
    csv_path = Path("/root/News-get/csv") / csv_filename

    files = sorted(folder_path.glob(f"{today}_*.txt"))
    rows = []

    for file in files:
        content = file.read_text(encoding="utf-8")
        sections = extract_sections(content)

        rows.append([
            today,
            file.name,
            sections["概要"],
            sections["詳細"],
            sections["対策"],
            sections["知見"],
            sections["URL"]
        ])

    # CSV保存（UTF-8 BOM + CRLF）
    with open(csv_path, "w", encoding="utf-8-sig", newline="\r\n") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(["日付", "ファイル名", "概要", "詳細", "対策", "知見", "URL"])
        writer.writerows(rows)

    print(f"[CSV保存完了] {csv_path} に {len(rows)} 件の要約を保存しました。")

# 実行
if __name__ == "__main__":
    save_to_csv()
```

## 出力仕様
- ファイル名：`summary_YYYYMMDD.csv`
- 文字コード：UTF-8（BOM付き）→ Excel互換
- 改行コード：CRLF（Windows標準）
- フィールド：すべて `"..."` で囲み、改行・カンマを安全に処理

