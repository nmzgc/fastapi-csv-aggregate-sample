# CSV集計API

CSVをアップロードし、指定した列でグループ分けして、件数と数値の合計をJSONで返すFastAPIのサンプルです。例では、店舗ごとの売上件数と売上金額を集計します。

## 起動

Python 3.12で動作確認しています。プロジェクトのルートで以下を実行してください。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app
```

Windows PowerShellでは、仮想環境を有効にする行を `& .\.venv\Scripts\Activate.ps1` に置き換えてください。起動後はブラウザーで `http://127.0.0.1:8000/docs` を開き、Swagger UIからも試せます。

## 実行例

### ヘルスチェック

```sh
curl http://127.0.0.1:8000/health
```

```json
{"status":"ok"}
```

### CSVを集計

同梱の `sample.csv` を使います。 `file`、`group_by`、`value` の３つを multipart/form-data で送ります。PowerShellで実行する場合は `curl.exe` を使い、コマンドを１行で入力してください。

```sh
curl -X POST http://127.0.0.1:8000/aggregate \
  -F "file=@sample.csv;type=text/csv" \
  -F "group_by=店舗名" \
  -F "value=売上金額"
```

```json
{
  "groups": [
    {"group": "東京店", "count": 2, "total": 1500.0},
    {"group": "大阪店", "count": 1, "total": 800.0}
  ],
  "total_rows": 4,
  "excluded_rows": 1
}
```

- `groups` は有効なデータにグループが最初に現れた順です。 `count` はそのグループで集計に使った行数です。
- `total_rows` はヘッダーと完全な空行を除いたデータ行数で、数値の不正で除外した行も含みます。 `excluded_rows` は除外した行の数です。全件が除外された場合は `groups` が空になります。
- 数値列が空欄、非数値、NaN、無限大の場合は、その行を除外します。桁区切りのカンマや通貨記号は数値として扱いません。
- UTF-8 BOMがある場合はUTF-8として読み、BOMがなければUTF-8、CP932の順で試します。列名はヘッダーと完全に一致させてください。

### エラー

指定列がない場合は、たとえば HTTP 400 と `{"detail":"指定された列がCSVにありません: 利益"}` を返します。空ファイル、ヘッダーのみ、列数が揃わないCSV、読み取れないCSVも400です。必須フォーム項目が欠けている場合はFastAPIが422を返します。CSVファイルの上限は2 MiBで、超過時は413です。

## テスト

```sh
python -m pytest -q
```

FastAPIのTestClientで、正常な集計、列指定エラー、不正値の除外、空CSV、CP932とBOM付きUTF-8などを検証します。テスト用にUvicornを起動する必要はありません。

## 使用技術

- **FastAPI / Pydantic / Uvicorn** — ルーティング、JSONレスポンスの型定義、ASGIサーバー。
- **python-multipart / csv** — ファイル付きフォームとCSVの読み取り。
- **pytest / HTTPX** — TestClientを使ったAPIのテスト。
- **float / math.fsum** — 数値化と浮動小数点の合計。金額を厳密に扱う会計用途では、最小通貨単位の整数や十進演算が適しています。
