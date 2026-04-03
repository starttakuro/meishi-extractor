"""
extractor.py
------------
Claude API（Vision）を使って名刺・名簿画像からデータを抽出する。
"""

import base64
import json
import re
from datetime import date

import anthropic

# ── 定数 ──────────────────────────────────────────────────────────────
COLUMNS = ["氏名", "ｶﾅ", "社名", "ZIP", "住所", "TEL", "生年月日", "項", "役職", "備考", "入力日"]

SYSTEM_PROMPT = """あなたはデータ入力アシスタントです。提供された画像から以下のルールでデータを抽出し、JSON配列で返してください。

カラム: ["氏名", "ｶﾅ", "社名", "ZIP", "住所", "TEL", "生年月日", "項", "役職", "備考", "入力日"]

ルール:
1. 氏名のスペース: 氏と名の間のスペースは、文字数に関わらず「半角スペース2個」で統一。
2. 文字幅: カタカナ、英数字、記号はすべて「半角」。
3. 社名の略称化: 株式会社→(株)、有限会社→(有)、合同会社→(合)。
4. 住所: 都道府県名は削除し、「丁目・番・号・番地」などはハイフン（-）に置換。
5. 電話番号: 携帯番号を最優先でTEL欄へ。固定やFAXは備考欄へ。
6. 日付: 生年月日と入力日は『YYYY.MMDD』形式。入力日は実行日の日付。

出力形式の厳守:
- JSON配列のみを返してください（説明文・Markdownコードブロック不要）。
- 人物が複数いる場合は複数オブジェクトを配列に含めてください。
- 不明なフィールドは空文字 "" にしてください。
- 例: [{"氏名": "山田  太郎", "ｶﾅ": "ﾔﾏﾀﾞ  ﾀﾛｳ", "社名": "(株)サンプル商事", "ZIP": "150-0001", "住所": "渋谷区神宮前1-2-3", "TEL": "090-1234-5678", "生年月日": "", "項": "", "役職": "営業部長", "備考": "TEL: 03-1234-5678", "入力日": "2026.0404"}]
"""


def _today_str() -> str:
    """本日日付を YYYY.MMDD 形式で返す（例: 2026.0404）"""
    d = date.today()
    return d.strftime("%Y.") + d.strftime("%m%d")


def extract_from_image(
    img_data: tuple[bytes, str],
    api_key: str,
    model: str = "claude-opus-4-6",
) -> list[dict]:
    """
    1枚の画像（bytes, media_type）を Claude API へ送り、
    抽出結果の dict リストを返す。
    エラー時は空リストを返す。
    """
    img_bytes, media_type = img_data
    img_b64 = base64.standard_b64encode(img_bytes).decode("utf-8")
    today = _today_str()

    client = anthropic.Anthropic(api_key=api_key)

    user_message = {
        "role": "user",
        "content": [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": img_b64,
                },
            },
            {
                "type": "text",
                "text": f"この画像からデータを抽出してJSON配列で返してください。本日の入力日は {today} です。",
            },
        ],
    }

    try:
        response = client.messages.create(
            model=model,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=[user_message],
        )
        raw_text = response.content[0].text.strip()
        return _parse_json(raw_text)
    except Exception as e:
        # 呼び出し元で表示するためにそのまま再 raise
        raise RuntimeError(f"Claude API エラー: {e}") from e


def _parse_json(text: str) -> list[dict]:
    """
    Claude のレスポンスから JSON 配列を安全に取り出す。
    Markdown コードブロックが含まれていても対応。
    """
    # コードブロック除去
    text = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE).strip().strip("`").strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # 配列部分だけ抽出を試みる
        m = re.search(r"\[.*\]", text, re.DOTALL)
        if not m:
            return []
        data = json.loads(m.group())

    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []

    # カラムが不足している場合は空文字で補完
    result = []
    for item in data:
        if not isinstance(item, dict):
            continue
        record = {col: str(item.get(col, "")) for col in COLUMNS}
        result.append(record)

    return result
