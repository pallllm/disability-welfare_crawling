"""
分類処理モジュール

Claude APIを使用して記事をカテゴリ分類する。
"""

import json
import logging
from typing import Any

import anthropic

logger = logging.getLogger(__name__)

CLASSIFICATION_PROMPT = """あなたは障害福祉分野の専門家です。
以下の情報を読み、最も適切なカテゴリを1つ選んでください。

カテゴリ:
1. 就労継続支援B型 - B型事業所、工賃、生産活動、非雇用型に関する情報
2. 就労継続支援A型 - A型事業所、雇用契約、最低賃金、スコア方式に関する情報
3. 就労移行支援 - 一般就労への移行、定着支援、就職率に関する情報
4. 就労全般 - 上記に明確に分類できない障害者就労支援全般の情報

情報:
タイトル: {title}
概要: {description}

以下のJSON形式で回答してください。JSONのみを出力し、他の文章は含めないでください:
{{
  "category": "カテゴリ名",
  "confidence": 0.0から1.0の数値,
  "reason": "判定理由（簡潔に）"
}}"""


class Classifier:
    """Claude APIを使用した記事分類器"""

    def __init__(self, api_key: str, categories: list[dict] | None = None):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = "claude-sonnet-4-20250514"
        self.categories = categories or []

        # カテゴリ名のリスト
        self.valid_categories = [
            "就労継続支援B型",
            "就労継続支援A型",
            "就労移行支援",
            "就労全般"
        ]

    def classify(self, title: str, description: str = "") -> dict[str, Any]:
        """記事をカテゴリ分類"""
        if not title:
            return {
                "category": "就労全般",
                "confidence": 0.0,
                "reason": "タイトルが空のため分類不可"
            }

        # まずキーワードベースで簡易分類を試みる
        keyword_result = self._keyword_classify(title, description)
        if keyword_result and keyword_result.get("confidence", 0) >= 0.8:
            return keyword_result

        # Claude APIで分類
        try:
            return self._api_classify(title, description)
        except Exception as e:
            logger.error(f"API classification failed: {e}")
            # フォールバック：キーワード分類結果またはデフォルト
            if keyword_result:
                return keyword_result
            return {
                "category": "就労全般",
                "confidence": 0.5,
                "reason": "API分類失敗のためデフォルト"
            }

    def _keyword_classify(self, title: str, description: str = "") -> dict[str, Any] | None:
        """キーワードベースの簡易分類"""
        text = f"{title} {description}".lower()

        # B型キーワード
        b_keywords = ["b型", "工賃", "生産活動", "非雇用型", "就労継続支援b"]
        if any(kw in text for kw in b_keywords):
            return {
                "category": "就労継続支援B型",
                "confidence": 0.9,
                "reason": "B型関連キーワードを検出"
            }

        # A型キーワード
        a_keywords = ["a型", "スコア方式", "就労継続支援a"]
        if any(kw in text for kw in a_keywords):
            # 「最低賃金」「雇用契約」は一般的な用語なので除外
            return {
                "category": "就労継続支援A型",
                "confidence": 0.9,
                "reason": "A型関連キーワードを検出"
            }

        # 就労移行支援キーワード
        transition_keywords = ["移行支援", "就労移行", "定着支援", "就職率"]
        if any(kw in text for kw in transition_keywords):
            return {
                "category": "就労移行支援",
                "confidence": 0.9,
                "reason": "就労移行支援関連キーワードを検出"
            }

        # 障害福祉関連の一般キーワード
        general_keywords = ["就労支援", "障害者雇用", "職業訓練", "ジョブコーチ", "障害福祉", "報酬改定"]
        if any(kw in text for kw in general_keywords):
            return {
                "category": "就労全般",
                "confidence": 0.7,
                "reason": "障害福祉一般キーワードを検出"
            }

        return None

    def _api_classify(self, title: str, description: str = "") -> dict[str, Any]:
        """Claude APIを使用した分類"""
        prompt = CLASSIFICATION_PROMPT.format(
            title=title,
            description=description or "（概要なし）"
        )

        message = self.client.messages.create(
            model=self.model,
            max_tokens=256,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        response_text = message.content[0].text.strip()

        # JSONをパース
        try:
            # JSONブロックを抽出（```json ... ``` の形式にも対応）
            if "```json" in response_text:
                start = response_text.find("```json") + 7
                end = response_text.find("```", start)
                response_text = response_text[start:end].strip()
            elif "```" in response_text:
                start = response_text.find("```") + 3
                end = response_text.find("```", start)
                response_text = response_text[start:end].strip()

            result = json.loads(response_text)

            # カテゴリの妥当性チェック
            category = result.get("category", "就労全般")
            if category not in self.valid_categories:
                category = "就労全般"

            return {
                "category": category,
                "confidence": float(result.get("confidence", 0.5)),
                "reason": result.get("reason", "")
            }

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse API response: {e}")
            return {
                "category": "就労全般",
                "confidence": 0.5,
                "reason": "APIレスポンスのパース失敗"
            }

    def is_welfare_related(self, title: str, description: str = "") -> bool:
        """障害福祉関連の情報かどうか判定"""
        text = f"{title} {description}".lower()

        welfare_keywords = [
            "障害", "福祉", "就労", "雇用", "支援",
            "b型", "a型", "移行", "工賃", "報酬改定",
            "サービス費", "給付", "自立支援"
        ]

        return any(kw in text for kw in welfare_keywords)
