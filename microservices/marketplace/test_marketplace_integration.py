"""Интеграционные тесты на работающих Marketplace и Recommendations."""

import json
import os
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

BASE_URL = os.getenv("MARKETPLACE_URL", "http://127.0.0.1:8000")
API = f"{BASE_URL}/api/v1/recommendations"


def test_homepage_renders_three_books():
    with urlopen(f"{BASE_URL}/", timeout=5) as response:
        page = response.read().decode("utf-8")
    assert "<title>Online Books For You</title>" in page
    assert page.count("<li>") == 3


def test_homepage_category():
    with urlopen(f"{BASE_URL}/?category=self_help", timeout=5) as response:
        page = response.read().decode("utf-8")
    assert 'href="/?category=self_help" aria-current="true"' in page
    assert "The 7 Habits of Highly Effective People" in page
    assert "Man&#x27;s Search for Meaning" in page


def test_api_returns_recommendations():
    with urlopen(f"{API}?user_id=1&category=science_fiction&max_results=2", timeout=5) as response:
        assert response.status == 200
        books = json.load(response)
    assert len(books) == 2
    assert len({book["id"] for book in books}) == 2
    assert all(set(book) == {"id", "title"} and 5 <= book["id"] <= 8 for book in books)


def test_api_excludes_read_books():
    with urlopen(
        f"{API}?user_id=1&category=science_fiction&exclude_ids=5&exclude_ids=6", timeout=5
    ) as response:
        books = json.load(response)
    assert sorted(book["id"] for book in books) == [7, 8]


def test_grpc_invalid_argument_becomes_http_400():
    with pytest.raises(HTTPError) as error:
        urlopen(f"{API}?user_id=0", timeout=5)
    assert error.value.code == 400
    assert json.load(error.value) == {"detail": "user_id must be positive"}


@pytest.mark.parametrize(
    "query",
    [
        "user_id=1&max_results=50",
        "user_id=1&category=other",
        "category=mystery",
        "user_id=2147483648",
        "user_id=1&exclude_ids=2147483648",
    ],
)
def test_fastapi_validation(query):
    with pytest.raises(HTTPError) as error:
        urlopen(f"{API}?{query}", timeout=5)
    assert error.value.code == 422


def test_swagger_uses_local_assets():
    with urlopen(f"{BASE_URL}/docs", timeout=5) as response:
        page = response.read().decode()
    for asset in ("swagger-ui.css", "swagger-ui-bundle.js"):
        path = f"/static-offline-docs/{asset}"
        assert path in page
        with urlopen(BASE_URL + path, timeout=5) as response:
            assert response.status == 200 and response.read(1)
    with urlopen(f"{BASE_URL}/openapi.json", timeout=5) as response:
        assert "/api/v1/recommendations" in json.load(response)["paths"]
