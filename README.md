# 障害福祉情報クローリングボット

障害福祉分野（特に就労支援関連）の最新情報を自動収集し、カテゴリ別にフィルタリングしてSlackに通知するシステムです。

## 機能

- **情報クローリング**: 厚生労働省、WAM NET、東京都福祉局等から新着情報を定期取得
- **カテゴリ分類**: Claude APIを使用して4カテゴリに自動分類
  - 就労継続支援B型
  - 就労継続支援A型
  - 就労移行支援
  - 就労全般
- **重複排除**: 既に取得済みの情報をスキップ
- **Slack通知**: カテゴリ別に整形して通知
- **履歴管理**: 取得情報をGoogle スプレッドシートに蓄積

## セットアップ

### 1. 依存関係のインストール

```bash
pip install -r requirements.txt
```

### 2. 環境変数の設定

以下の環境変数を設定してください:

| 環境変数 | 説明 |
|---------|------|
| `ANTHROPIC_API_KEY` | Anthropic API キー |
| `SLACK_WEBHOOK_URL` | Slack Incoming Webhook URL |
| `GOOGLE_CREDENTIALS` | Google サービスアカウントのJSON認証情報 |
| `SPREADSHEET_ID` | Google スプレッドシートのID |

### 3. Google スプレッドシートの準備

1. 新規スプレッドシートを作成
2. サービスアカウントにエディタ権限を付与
3. スプレッドシートIDを環境変数に設定

### 4. GitHub Secrets の設定（GitHub Actions使用時）

リポジトリの Settings > Secrets and variables > Actions で上記の環境変数を設定してください。

## 使用方法

### ローカル実行

```bash
python -m src.crawler
```

### GitHub Actions（自動実行）

- 毎日 JST 9:00 に自動実行されます
- 手動実行も可能です（Actions タブから workflow_dispatch）

## ディレクトリ構成

```
.
├── .github/
│   └── workflows/
│       └── crawl.yml          # GitHub Actions 定義
├── src/
│   ├── __init__.py
│   ├── crawler.py             # クローリング処理
│   ├── classifier.py          # Claude API分類
│   ├── notifier.py            # Slack通知
│   └── spreadsheet.py         # スプシ読み書き
├── config/
│   └── sources.yaml           # クロール対象定義
├── tests/
├── requirements.txt
└── README.md
```

## 設定

`config/sources.yaml` でクロール対象サイトやカテゴリを設定できます。

## ライセンス

Private
