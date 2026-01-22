"""
Slack通知モジュール

カテゴリ別に整形してSlackに通知する。
"""

import logging
from collections import defaultdict
from datetime import datetime
from typing import TYPE_CHECKING

import requests

if TYPE_CHECKING:
    from .crawler import Article

logger = logging.getLogger(__name__)

# カテゴリごとの絵文字
CATEGORY_EMOJI = {
    "就労継続支援B型": ":large_blue_diamond:",
    "就労継続支援A型": ":large_orange_diamond:",
    "就労移行支援": ":small_blue_diamond:",
    "就労全般": ":small_orange_diamond:",
}


class SlackNotifier:
    """Slack通知クラス"""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send_message(self, message: str) -> bool:
        """Slackにメッセージを送信"""
        try:
            response = requests.post(
                self.webhook_url,
                json={"text": message},
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            response.raise_for_status()
            logger.info("Message sent to Slack successfully")
            return True
        except requests.RequestException as e:
            logger.error(f"Failed to send message to Slack: {e}")
            return False

    def send_blocks(self, blocks: list[dict]) -> bool:
        """Slackにブロック形式でメッセージを送信"""
        try:
            response = requests.post(
                self.webhook_url,
                json={"blocks": blocks},
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            response.raise_for_status()
            logger.info("Blocks sent to Slack successfully")
            return True
        except requests.RequestException as e:
            logger.error(f"Failed to send blocks to Slack: {e}")
            return False

    def format_articles(self, articles: list["Article"]) -> str:
        """記事リストを通知用フォーマットに整形"""
        if not articles:
            return ""

        today = datetime.now().strftime("%Y-%m-%d")

        # カテゴリ別にグループ化
        by_category: dict[str, list] = defaultdict(list)
        for article in articles:
            by_category[article.category].append(article)

        # メッセージ組み立て
        lines = [
            f":mega: *障害福祉 新着情報* ({today})",
            ""
        ]

        # カテゴリ順序
        category_order = [
            "就労継続支援B型",
            "就労継続支援A型",
            "就労移行支援",
            "就労全般"
        ]

        for category in category_order:
            if category not in by_category:
                continue

            cat_articles = by_category[category]
            emoji = CATEGORY_EMOJI.get(category, ":page_facing_up:")

            lines.append("━" * 20)
            lines.append(f"{emoji} *{category}* ({len(cat_articles)}件)")
            lines.append("━" * 20)
            lines.append("")

            for article in cat_articles:
                lines.append(f":page_with_curl: *{article.title}*")
                source_date = f"{article.source}"
                if article.published_date:
                    source_date += f" | {article.published_date}"
                lines.append(f"    └ {source_date}")
                lines.append(f"    └ {article.url}")
                lines.append("")

        return "\n".join(lines)

    def send_articles(self, articles: list["Article"]) -> bool:
        """記事リストをSlackに通知"""
        if not articles:
            logger.info("No articles to notify")
            return True

        message = self.format_articles(articles)
        return self.send_message(message)

    def send_summary(self, total: int, by_category: dict[str, int]) -> bool:
        """サマリー通知を送信"""
        today = datetime.now().strftime("%Y-%m-%d")

        lines = [
            f":chart_with_upwards_trend: *クロール完了サマリー* ({today})",
            "",
            f"*合計*: {total}件の新着情報",
            ""
        ]

        for category, count in by_category.items():
            emoji = CATEGORY_EMOJI.get(category, ":page_facing_up:")
            lines.append(f"{emoji} {category}: {count}件")

        message = "\n".join(lines)
        return self.send_message(message)

    def send_error(self, error_message: str) -> bool:
        """エラー通知を送信"""
        today = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        message = f":warning: *クローラーエラー* ({today})\n\n```{error_message}```"
        return self.send_message(message)
