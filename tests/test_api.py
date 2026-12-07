from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

SAMPLE = Path(__file__).resolve().parents[1] / "sample.csv"


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def post_csv(client, content, group_by="店舗名", value="売上金額"):
    return client.post(
        "/aggregate",
        files={"file": ("sample.csv", content, "text/csv")},
        data={"group_by": group_by, "value": value},
    )


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_aggregate(client):
    content = "店舗名,売上金額\n東京店,1200\n大阪店,800\n東京店,300\n".encode("utf-8")
    response = post_csv(client, content)
    assert response.status_code == 200
    assert response.json() == {
        "groups": [
            {"group": "東京店", "count": 2, "total": 1500},
            {"group": "大阪店", "count": 1, "total": 800},
        ],
        "total_rows": 3,
        "excluded_rows": 0,
    }


@pytest.mark.parametrize("group_by,value,missing", [
    ("地域", "売上金額", "地域"),
    ("店舗名", "利益", "利益"),
])
def test_missing_column(client, group_by, value, missing):
    response = post_csv(client, SAMPLE.read_bytes(), group_by=group_by, value=value)
    assert response.status_code == 400
    assert missing in response.json()["detail"]


def test_invalid_numbers_are_excluded(client):
    content = "店舗名,売上金額\n東京店,0\n東京店,-3.5\n東京店,未入力\n大阪店,NaN\n大阪店,inf\n大阪店,\n"
    response = post_csv(client, content.encode("utf-8"))
    assert response.status_code == 200
    assert response.json() == {
        "groups": [{"group": "東京店", "count": 2, "total": -3.5}],
        "total_rows": 6,
        "excluded_rows": 4,
    }


@pytest.mark.parametrize("content", [b"", b"\n\r\n", "店舗名,売上金額\n".encode()])
def test_empty_csv(client, content):
    assert post_csv(client, content).status_code == 400


@pytest.mark.parametrize("encoding", ["cp932", "utf-8-sig"])
def test_csv_encoding(client, encoding):
    content = SAMPLE.read_text(encoding="utf-8").encode(encoding)
    response = post_csv(client, content)
    assert response.status_code == 200
    assert response.json()["groups"][0] == {"group": "東京店", "count": 2, "total": 1500}
    assert response.json()["excluded_rows"] == 1


def test_malformed_row(client):
    response = post_csv(client, "店舗名,売上金額\n東京店,1200,余分\n".encode())
    assert response.status_code == 400
    assert "列数" in response.json()["detail"]


def test_invalid_encoding_after_bom(client):
    response = post_csv(client, b"\xef\xbb\xbf\x81")
    assert response.status_code == 400
    assert "UTF-8" in response.json()["detail"]
