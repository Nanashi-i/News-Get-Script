import requests
import os
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from pathlib import Path
from google import genai
from google.genai import types
from google.genai.errors import ServerError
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
def gemini_text(title, text, max_retries=3, wait_seconds=60):
    api_key = os.getenv("GOOGLE_API_KEY")
    client = genai.Client(api_key=api_key)

    prompt = f"""
    あなたはITセキュリティのアナリストです。
    記事の内容をマークダウン形式でまとめてください。
    項目名は必ず以下の4つにしてください。

    1.概要:1行で要約
    2.詳細:3行の箇条書きでまとめる
    3.対策:5行で記載(脆弱性や情報漏洩の内容でなければ不要)
    4.アナリストとしての知見：5行ほどの箇条書きで記載

    記事：
    ##タイトル：{title}
    ##内容：{text}
    """

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[prompt],
                config=types.GenerateContentConfig(
                    max_output_tokens=7000,
                    temperature=0.9,
                    tools=[types.Tool(google_search=types.GoogleSearchRetrieval())]
                )
            )
            return "".join(part.text for part in response.parts)

        except ServerError as e:
            print(f"[Geminiエラー] 試行 {attempt}/{max_retries} → {e}")
            if attempt < max_retries:
                print(f"⏳ {wait_seconds}秒待機して再試行します...")
                time.sleep(wait_seconds)
            else:
                print("❌ Gemini要約失敗。スキップします。")
                return "[要約失敗]"

# ログイン処理
def login_to_site():
    session = requests.Session()
    login_url = os.getenv("MYNAVI_LOGIN_URL")
    payload = {
        "username": os.getenv("MYNAVI_USERNAME"),
        "password": os.getenv("MYNAVI_PASSWORD"),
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
    feed_url = os.getenv("RSS_FEED_URL")
    urls = fetch_rdf_urls(feed_url)
    #print(f"取得件数: {len(urls)}")
    save_new_urls_to_txt(urls)

    # 本文取得対象ファイル（今日の日付）
    today_file = f"/root/News-get/data/rss_urls_{datetime.now().strftime('%Y%m%d')}.txt"
    article_urls = load_urls_from_txt(today_file)

    # ログインしてセッション取得
    session = login_to_site()

    # 試しに1件だけ処理
#    for url in article_urls[:1]:
    for url in article_urls:
        title, main_text = fetch_article_content(session, url)
        # スクレイピングした内容をAIに投入して要約させる
        answer = gemini_text(title, main_text)
        time.sleep(30)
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
