"""API test REQ-01 đến REQ-03. Quy ước: lớp TestReqNN..., hàm test_positive_/negative_/edge_..."""
import pytest
from jsonschema import validate

from schemas import DISH, DISH_PAGE, ERROR


class TestReq01Pagination:
    def test_positive_default_page_has_5_items(self, api):
        r = api.get("/dishes")
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH_PAGE)
        assert body["page"] == 1
        assert body["limit"] == 5
        assert body["total"] == 10
        assert body["total_pages"] == 2
        assert len(body["items"]) == 5

    @pytest.mark.parametrize(
        "page, limit, expected_len, expected_pages",
        [
            (1, 1, 1, 10),
            (2, 5, 5, 2),
            (1, 20, 10, 1),
            (99, 5, 0, 2),
        ],
    )
    def test_edge_valid_page_and_limit(self, api, page, limit, expected_len, expected_pages):
        r = api.get("/dishes", params={"page": page, "limit": limit})
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH_PAGE)
        assert len(body["items"]) == expected_len
        assert body["total_pages"] == expected_pages

    @pytest.mark.parametrize(
        "field, params",
        [
            ("page", {"page": "0"}),
            ("page", {"page": "-1"}),
            ("page", {"page": "abc"}),
            ("page", {"page": "1.5"}),
            ("page", {"page": ""}),
            ("page", {"page": "²"}),
            ("limit", {"limit": "0"}),
            ("limit", {"limit": "-1"}),
            ("limit", {"limit": "21"}),
            ("limit", {"limit": "abc"}),
            ("limit", {"limit": "1.5"}),
            ("limit", {"limit": ""}),
        ],
    )
    def test_negative_invalid_pagination_returns_422(self, api, field, params):
        r = api.get("/dishes", params=params)
        assert r.status_code == 422
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "INVALID_PARAM"
        assert body["error"].get("field") == field


class TestReq02Filter:
    @pytest.mark.parametrize(
        "cat, expected_total",
        [("RICE", 2), ("rice", 2), ("NoOdLe", 3), ("drink", 3), ("SNACK", 2)],
    )
    def test_positive_filter_category_case_insensitive(self, api, cat, expected_total):
        r = api.get("/dishes", params={"category": cat, "limit": 20})
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH_PAGE)
        assert body["total"] == expected_total
        assert all(d["category"] == cat.upper() for d in body["items"])

    def test_positive_filter_available_true_excludes_out_of_stock(self, api):
        r = api.get("/dishes", params={"available": "true", "limit": 20})
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH_PAGE)
        assert body["total"] == 9
        assert all(d["stock"] > 0 for d in body["items"])
        assert 8 not in [d["id"] for d in body["items"]]

    def test_positive_combine_category_and_available(self, api):
        r = api.get("/dishes", params={"category": "drink", "available": "true", "limit": 20})
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 2
        assert 8 not in [d["id"] for d in body["items"]]

    @pytest.mark.parametrize("cat", ["SOUP", "INVALID"])
    def test_negative_unknown_category_returns_422(self, api, cat):
        r = api.get("/dishes", params={"category": cat})
        assert r.status_code == 422
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "INVALID_PARAM"
        assert body["error"].get("field") == "category"


class TestReq03DishDetail:
    def test_positive_get_available_dish(self, api):
        r = api.get("/dishes/1")
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH)
        assert body["id"] == 1
        assert body["available"] is True

    def test_edge_out_of_stock_dish_has_available_false(self, api):
        r = api.get("/dishes/8")
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH)
        assert body["stock"] == 0
        assert body["available"] is False

    def test_negative_not_found_returns_404(self, api):
        r = api.get("/dishes/9999")
        assert r.status_code == 404
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "DISH_NOT_FOUND"

    @pytest.mark.parametrize("raw_id", ["abc", "1.5", "-1", "²"])
    def test_negative_non_numeric_id_returns_422(self, api, raw_id):
        r = api.get(f"/dishes/{raw_id}")
        assert r.status_code == 422
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "INVALID_PARAM"
