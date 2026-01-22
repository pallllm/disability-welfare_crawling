"""
スプレッドシート連携モジュール

Google スプレッドシートに記事データを保存・取得する。
"""

import json
import logging
from typing import TYPE_CHECKING

import gspread
from google.oauth2.service_account import Credentials

if TYPE_CHECKING:
    from .crawler import Article

logger = logging.getLogger(__name__)

# Google Sheets API スコープ
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]

# シートのヘッダー
SHEET_HEADERS = [
    "ID",
    "取得日時",
    "ソース",
    "タイトル",
    "URL",
    "公開日",
    "カテゴリ",
    "概要",
    "通知済"
]


class SpreadsheetManager:
    """Google スプレッドシート管理クラス"""

    def __init__(self, credentials_json: str, spreadsheet_id: str):
        """
        Args:
            credentials_json: サービスアカウントのJSON認証情報（文字列）
            spreadsheet_id: スプレッドシートID
        """
        # 認証情報をパース
        creds_dict = json.loads(credentials_json)
        credentials = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)

        # gspreadクライアントを初期化
        self.client = gspread.authorize(credentials)
        self.spreadsheet_id = spreadsheet_id

        # スプレッドシートを開く
        self.spreadsheet = self.client.open_by_key(spreadsheet_id)
        self.sheet = self._get_or_create_sheet("crawled_data")

        # ヘッダーを確認・設定
        self._ensure_headers()

    def _get_or_create_sheet(self, sheet_name: str) -> gspread.Worksheet:
        """シートを取得または作成"""
        try:
            return self.spreadsheet.worksheet(sheet_name)
        except gspread.WorksheetNotFound:
            logger.info(f"Creating new worksheet: {sheet_name}")
            return self.spreadsheet.add_worksheet(
                title=sheet_name,
                rows=1000,
                cols=len(SHEET_HEADERS)
            )

    def _ensure_headers(self) -> None:
        """ヘッダー行を確認・設定"""
        try:
            first_row = self.sheet.row_values(1)
            if first_row != SHEET_HEADERS:
                self.sheet.update("A1", [SHEET_HEADERS])
                logger.info("Headers updated")
        except Exception as e:
            logger.warning(f"Failed to check headers: {e}")
            self.sheet.update("A1", [SHEET_HEADERS])

    def get_existing_urls(self) -> set[str]:
        """既存のURLリストを取得"""
        try:
            # E列（URL）のすべての値を取得
            url_column = self.sheet.col_values(5)
            # ヘッダーを除外
            urls = set(url_column[1:]) if len(url_column) > 1 else set()
            logger.info(f"Found {len(urls)} existing URLs")
            return urls
        except Exception as e:
            logger.error(f"Failed to get existing URLs: {e}")
            return set()

    def add_article(self, article: "Article") -> bool:
        """記事をスプレッドシートに追加"""
        try:
            row = [
                article.id,
                article.crawled_at,
                article.source,
                article.title,
                article.url,
                article.published_date,
                article.category,
                article.summary,
                str(article.notified).upper()
            ]
            self.sheet.append_row(row, value_input_option="USER_ENTERED")
            logger.debug(f"Added article: {article.title}")
            return True
        except Exception as e:
            logger.error(f"Failed to add article: {e}")
            return False

    def add_articles(self, articles: list["Article"]) -> int:
        """複数の記事を一括追加"""
        if not articles:
            return 0

        try:
            rows = []
            for article in articles:
                rows.append([
                    article.id,
                    article.crawled_at,
                    article.source,
                    article.title,
                    article.url,
                    article.published_date,
                    article.category,
                    article.summary,
                    str(article.notified).upper()
                ])

            self.sheet.append_rows(rows, value_input_option="USER_ENTERED")
            logger.info(f"Added {len(rows)} articles in batch")
            return len(rows)
        except Exception as e:
            logger.error(f"Failed to add articles in batch: {e}")
            return 0

    def update_notified_status(self, article_id: str, notified: bool = True) -> bool:
        """通知済みステータスを更新"""
        try:
            # ID列（A列）で検索
            cell = self.sheet.find(article_id, in_column=1)
            if cell:
                # I列（通知済）を更新
                self.sheet.update_cell(cell.row, 9, str(notified).upper())
                logger.debug(f"Updated notified status for {article_id}")
                return True
            else:
                logger.warning(f"Article not found: {article_id}")
                return False
        except Exception as e:
            logger.error(f"Failed to update notified status: {e}")
            return False

    def get_article_count(self) -> int:
        """記事の総数を取得"""
        try:
            all_values = self.sheet.get_all_values()
            # ヘッダーを除外
            return max(0, len(all_values) - 1)
        except Exception as e:
            logger.error(f"Failed to get article count: {e}")
            return 0

    def get_articles_by_category(self, category: str) -> list[dict]:
        """カテゴリ別に記事を取得"""
        try:
            records = self.sheet.get_all_records()
            return [r for r in records if r.get("カテゴリ") == category]
        except Exception as e:
            logger.error(f"Failed to get articles by category: {e}")
            return []

    def get_recent_articles(self, limit: int = 50) -> list[dict]:
        """最新の記事を取得"""
        try:
            records = self.sheet.get_all_records()
            # 取得日時でソート（降順）
            sorted_records = sorted(
                records,
                key=lambda x: x.get("取得日時", ""),
                reverse=True
            )
            return sorted_records[:limit]
        except Exception as e:
            logger.error(f"Failed to get recent articles: {e}")
            return []
