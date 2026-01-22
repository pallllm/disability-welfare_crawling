"""
クローリング処理モジュール

指定サイトから新着情報を定期取得する。
"""

import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

import requests
import yaml
from bs4 import BeautifulSoup

from .classifier import Classifier
from .notifier import SlackNotifier
from .spreadsheet import SpreadsheetManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@dataclass
class Article:
    """取得した記事情報"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    crawled_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    source: str = ""
    title: str = ""
    url: str = ""
    published_date: str = ""
    category: str = ""
    summary: str = ""
    notified: bool = False
    confidence: float = 0.0


class WelfareCrawler:
    """障害福祉情報クローラー"""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            config_path = Path(__file__).parent.parent / "config" / "sources.yaml"

        with open(config_path, "r", encoding="utf-8") as f:
            self.config = yaml.safe_load(f)

        crawler_config = self.config.get("crawler", {})
        self.request_interval = crawler_config.get("request_interval", 2)
        self.user_agent = crawler_config.get("user_agent", "WelfareCrawler/1.0")
        self.timeout = crawler_config.get("timeout", 30)

        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
        })

        # 外部サービス連携
        self.spreadsheet: Optional[SpreadsheetManager] = None
        self.classifier: Optional[Classifier] = None
        self.notifier: Optional[SlackNotifier] = None

        self._init_services()

    def _init_services(self):
        """外部サービスを初期化"""
        # Google Spreadsheet
        google_creds = os.environ.get("GOOGLE_CREDENTIALS")
        spreadsheet_id = os.environ.get("SPREADSHEET_ID")
        if google_creds and spreadsheet_id:
            try:
                self.spreadsheet = SpreadsheetManager(google_creds, spreadsheet_id)
                logger.info("Google Spreadsheet connected")
            except Exception as e:
                logger.warning(f"Failed to connect to Spreadsheet: {e}")

        # Claude API
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        if anthropic_key:
            try:
                self.classifier = Classifier(anthropic_key, self.config.get("categories", []))
                logger.info("Claude API classifier initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize classifier: {e}")

        # Slack
        slack_webhook = os.environ.get("SLACK_WEBHOOK_URL")
        if slack_webhook:
            try:
                self.notifier = SlackNotifier(slack_webhook)
                logger.info("Slack notifier initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize Slack notifier: {e}")

    def _check_robots_txt(self, base_url: str) -> bool:
        """robots.txtを確認（簡易チェック）"""
        try:
            robots_url = urljoin(base_url, "/robots.txt")
            response = self.session.get(robots_url, timeout=10)
            if response.status_code == 200:
                # 簡易的にDisallow: /をチェック
                if "Disallow: /" in response.text and "Disallow: / " not in response.text:
                    # 完全なブロックの場合のみFalse
                    lines = response.text.split("\n")
                    for line in lines:
                        if line.strip() == "Disallow: /":
                            return False
            return True
        except Exception:
            return True  # 取得できない場合は許可とみなす

    def _fetch_page(self, url: str) -> Optional[BeautifulSoup]:
        """ページを取得してパース"""
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            response.encoding = response.apparent_encoding or "utf-8"
            return BeautifulSoup(response.text, "lxml")
        except requests.RequestException as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None

    def _extract_articles(
        self,
        soup: BeautifulSoup,
        source_name: str,
        base_url: str,
        selectors: dict
    ) -> list[Article]:
        """ページから記事情報を抽出"""
        articles = []

        news_selector = selectors.get("news_list", "")
        if not news_selector:
            return articles

        # 複数のセレクタを試す
        for selector in news_selector.split(","):
            selector = selector.strip()
            items = soup.select(selector)
            if items:
                break
        else:
            items = []

        for item in items:
            try:
                # リンク要素を取得
                link_elem = item.select_one(selectors.get("link", "a"))
                if not link_elem or not link_elem.get("href"):
                    # アイテム自体がaタグの場合
                    if item.name == "a" and item.get("href"):
                        link_elem = item
                    else:
                        continue

                # タイトルを取得
                title_elem = item.select_one(selectors.get("title", "a"))
                if title_elem:
                    title = title_elem.get_text(strip=True)
                else:
                    title = link_elem.get_text(strip=True)

                if not title:
                    continue

                # URLを絶対パスに変換
                href = link_elem.get("href", "")
                full_url = urljoin(base_url, href)

                # 日付を取得
                date_elem = item.select_one(selectors.get("date", ".date"))
                pub_date = ""
                if date_elem:
                    pub_date = date_elem.get_text(strip=True)

                article = Article(
                    source=source_name,
                    title=title,
                    url=full_url,
                    published_date=pub_date
                )
                articles.append(article)

            except Exception as e:
                logger.debug(f"Failed to extract article: {e}")
                continue

        return articles

    def crawl_source(self, source: dict) -> list[Article]:
        """単一ソースをクロール"""
        source_name = source.get("name", "Unknown")
        base_url = source.get("base_url", "")
        pages = source.get("pages", [])

        logger.info(f"Crawling source: {source_name}")

        if not self._check_robots_txt(base_url):
            logger.warning(f"Blocked by robots.txt: {base_url}")
            return []

        all_articles = []

        for page in pages:
            path = page.get("path", "")
            full_url = urljoin(base_url, path)
            selectors = page.get("selectors", {})

            soup = self._fetch_page(full_url)
            if soup:
                articles = self._extract_articles(soup, source_name, base_url, selectors)
                all_articles.extend(articles)
                logger.info(f"Found {len(articles)} articles from {full_url}")

            time.sleep(self.request_interval)

        return all_articles

    def crawl_all(self, priority: Optional[str] = None) -> list[Article]:
        """全ソースをクロール"""
        sources = self.config.get("sources", [])

        if priority:
            sources = [s for s in sources if s.get("priority") == priority]

        all_articles = []

        for source in sources:
            articles = self.crawl_source(source)
            all_articles.extend(articles)

        logger.info(f"Total articles crawled: {len(all_articles)}")
        return all_articles

    def filter_new_articles(self, articles: list[Article]) -> list[Article]:
        """重複を排除して新規記事のみ返す"""
        if not self.spreadsheet:
            logger.warning("Spreadsheet not configured, skipping duplicate check")
            return articles

        existing_urls = self.spreadsheet.get_existing_urls()
        new_articles = [a for a in articles if a.url not in existing_urls]

        logger.info(f"New articles after duplicate check: {len(new_articles)}/{len(articles)}")
        return new_articles

    def classify_articles(self, articles: list[Article]) -> list[Article]:
        """記事をカテゴリ分類"""
        if not self.classifier:
            logger.warning("Classifier not configured, using default category")
            for article in articles:
                article.category = "就労全般"
            return articles

        for article in articles:
            try:
                result = self.classifier.classify(article.title, article.summary)
                article.category = result.get("category", "就労全般")
                article.confidence = result.get("confidence", 0.0)
                logger.debug(f"Classified '{article.title}' as '{article.category}'")
            except Exception as e:
                logger.warning(f"Classification failed for '{article.title}': {e}")
                article.category = "就労全般"

        return articles

    def save_articles(self, articles: list[Article]) -> None:
        """記事をスプレッドシートに保存"""
        if not self.spreadsheet:
            logger.warning("Spreadsheet not configured, skipping save")
            return

        for article in articles:
            self.spreadsheet.add_article(article)

        logger.info(f"Saved {len(articles)} articles to spreadsheet")

    def notify_articles(self, articles: list[Article]) -> None:
        """記事をSlackに通知"""
        if not self.notifier:
            logger.warning("Slack notifier not configured, skipping notification")
            return

        if not articles:
            logger.info("No articles to notify")
            return

        self.notifier.send_articles(articles)

        # 通知済みフラグを更新
        for article in articles:
            article.notified = True

        logger.info(f"Notified {len(articles)} articles to Slack")

    def run(self, priority: str = "high") -> None:
        """クローラーを実行"""
        logger.info("Starting welfare crawler...")

        # 1. クロール実行
        articles = self.crawl_all(priority=priority)

        if not articles:
            logger.info("No articles found")
            return

        # 2. 重複排除
        new_articles = self.filter_new_articles(articles)

        if not new_articles:
            logger.info("No new articles to process")
            return

        # 3. 分類
        classified_articles = self.classify_articles(new_articles)

        # 4. 保存
        self.save_articles(classified_articles)

        # 5. 通知
        self.notify_articles(classified_articles)

        logger.info("Crawler finished successfully")


def main():
    """メインエントリーポイント"""
    crawler = WelfareCrawler()
    crawler.run(priority="high")


if __name__ == "__main__":
    main()
