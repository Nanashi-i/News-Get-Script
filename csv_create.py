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