"""CSVの数値列を指定した列でグループ集計するAPI。"""

import codecs
import csv
import io
import math
from collections import defaultdict
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

app = FastAPI(title="CSV集計API", version="1.0.0")
MAX_CSV_BYTES = 2 * 1024 * 1024


class Group(BaseModel):
    group: str
    count: int
    total: float


class AggregateResult(BaseModel):
    groups: list[Group]
    total_rows: int
    excluded_rows: int


def decode_csv(content: bytes) -> str:
    # BOM付きのファイルはUTF-8として扱い、壊れていれば明示的にエラーにする。
    encodings = ("utf-8-sig",) if content.startswith(codecs.BOM_UTF8) else ("utf-8", "cp932")
    for encoding in encodings:
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise HTTPException(400, "CSVをUTF-8またはCP932で保存してください。")


def aggregate_csv(source: str, group_by: str, value: str) -> AggregateResult:
    reader = csv.reader(io.StringIO(source, newline=""), strict=True)
    groups: dict[str, list[float]] = defaultdict(list)
    total_rows = 0
    excluded_rows = 0

    try:
        header = next((row for row in reader if row), None)
        if header is None:
            raise HTTPException(400, "CSVが空です。ヘッダーとデータ行を入れてください。")
        if any(not column.strip() for column in header) or len(set(header)) != len(header):
            raise HTTPException(400, "CSVのヘッダーに空欄または重複があります。列名を確認してください。")

        missing = list(dict.fromkeys(name for name in (group_by, value) if name not in header))
        if missing:
            raise HTTPException(400, "指定された列がCSVにありません: " + "、".join(missing))
        group_index, value_index = header.index(group_by), header.index(value)

        for row in reader:
            if not row:
                continue
            total_rows += 1
            if len(row) != len(header):
                raise HTTPException(400, f"データ行 {total_rows} の列数がヘッダーと一致しません。")
            try:
                amount = float(row[value_index])
            except ValueError:
                excluded_rows += 1
                continue
            # NaNとInfinityはJSONの数値として出力できないため、除外する。
            if not math.isfinite(amount):
                excluded_rows += 1
                continue
            groups[row[group_index]].append(amount)
    except csv.Error as exc:
        raise HTTPException(400, "CSVを読み取れません。引用符やセルの長さを確認してください。") from exc

    if total_rows == 0:
        raise HTTPException(400, "CSVにデータ行がありません。ヘッダーの下にデータを入れてください。")

    try:
        results = [
            Group(group=name, count=len(amounts), total=math.fsum(amounts))
            for name, amounts in groups.items()
        ]
    except OverflowError as exc:
        raise HTTPException(400, "合計値が処理できる範囲を超えています。入力値を確認してください。") from exc

    return AggregateResult(groups=results, total_rows=total_rows, excluded_rows=excluded_rows)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/aggregate", response_model=AggregateResult)
def aggregate(
    file: Annotated[UploadFile, File(description="UTF-8またはCP932のCSV")],
    group_by: Annotated[str, Form(description="集計キーの列名")],
    value: Annotated[str, Form(description="合計する数値列の列名")],
) -> AggregateResult:
    # 同期ルートで読み取りと集計を行い、イベントループをブロックしない。
    content = file.file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(413, "CSVは2 MiB以下にしてください。")
    return aggregate_csv(decode_csv(content), group_by, value)
