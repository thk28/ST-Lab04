"""API test REQ-08 đến REQ-12: đặt món, tồn kho, quyền sở hữu đơn, trạng thái và hợp đồng chung."""
import time

import pytest
from jsonschema import validate

from schemas import ERROR, ORDER


class TestReq08CreateOrder:
    def test_positive_create_order_calculates_total(self, api, sv1_headers, create_dish, order):
        d1 = create_dish(price=25_000, stock=10)
        d2 = create_dish(price=15_000, stock=10)
        created = order(sv1_headers, [{"dish_id": d1["id"], "quantity": 2}, {"dish_id": d2["id"], "quantity": 3}])
        validate(created, ORDER)
        assert created["status"] == "PENDING"
        assert created["items"][0]["unit_price"] == 25_000
        assert created["items"][0]["line_total"] == 50_000
        assert created["items"][1]["unit_price"] == 15_000
        assert created["items"][1]["line_total"] == 45_000
        assert created["total"] == 95_000

    def test_edge_five_items_and_quantity_boundaries(self, api, sv1_headers, create_dish, order):
        dishes = [create_dish(price=10_000 * (i + 1), stock=15) for i in range(5)]
        items = [
            {"dish_id": dishes[0]["id"], "quantity": 1},
            {"dish_id": dishes[1]["id"], "quantity": 10},
            {"dish_id": dishes[2]["id"], "quantity": 2},
            {"dish_id": dishes[3]["id"], "quantity": 3},
            {"dish_id": dishes[4]["id"], "quantity": 1},
        ]
        created = order(sv1_headers, items)
        validate(created, ORDER)
        assert len(created["items"]) == 5
        assert created["total"] == 440_000

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"items": []},
            {"items": "khong-phai-list"},
            {"items": [{"dish_id": i, "quantity": 1} for i in range(1, 7)]},
            {"items": [{"dish_id": 1, "quantity": 1}, {"dish_id": 1, "quantity": 2}]},
            {"items": [{"dish_id": 1, "quantity": 0}]},
            {"items": [{"dish_id": 1, "quantity": 11}]},
            {"items": [{"dish_id": 1, "quantity": True}]},
            {"items": [{"dish_id": 1, "quantity": "2"}]},
            {"items": [{"dish_id": 0, "quantity": 1}]},
            {"items": [{"dish_id": True, "quantity": 1}]},
        ],
    )
    def test_negative_invalid_items_returns_422(self, api, sv1_headers, payload):
        r = api.post("/orders", headers=sv1_headers, json=payload)
        assert r.status_code == 422
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert body["error"].get("field") == "items"

    def test_negative_staff_cannot_create_order_returns_403(self, api, staff_headers):
        r = api.post("/orders", headers=staff_headers, json={"items": [{"dish_id": 1, "quantity": 1}]})
        assert r.status_code == 403
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "FORBIDDEN"

    def test_negative_no_token_returns_401(self, api):
        r = api.post("/orders", json={"items": [{"dish_id": 1, "quantity": 1}]})
        assert r.status_code == 401
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "UNAUTHORIZED"


class TestReq09Stock:
    def test_positive_order_deducts_stock(self, api, sv1_headers, create_dish, order):
        d1 = create_dish(stock=10)
        d2 = create_dish(stock=8)
        order(sv1_headers, [{"dish_id": d1["id"], "quantity": 3}, {"dish_id": d2["id"], "quantity": 2}])
        assert api.get(f"/dishes/{d1['id']}").json()["stock"] == 7
        assert api.get(f"/dishes/{d2['id']}").json()["stock"] == 6

    def test_edge_order_exact_remaining_stock(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=2)
        order(sv1_headers, [{"dish_id": dish["id"], "quantity": 2}])
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 0

    def test_negative_out_of_stock_is_atomic(self, api, sv1_headers, create_dish):
        d1 = create_dish(stock=10)
        d2 = create_dish(stock=2)
        r = api.post(
            "/orders",
            headers=sv1_headers,
            json={"items": [{"dish_id": d1["id"], "quantity": 3}, {"dish_id": d2["id"], "quantity": 3}]},
        )
        assert r.status_code == 409
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "OUT_OF_STOCK"
        assert body["error"].get("dish_id") == d2["id"]
        assert api.get(f"/dishes/{d1['id']}").json()["stock"] == 10
        assert api.get(f"/dishes/{d2['id']}").json()["stock"] == 2

    def test_negative_missing_dish_in_second_line_is_atomic(self, api, sv1_headers, create_dish):
        d1 = create_dish(stock=10)
        r = api.post(
            "/orders",
            headers=sv1_headers,
            json={"items": [{"dish_id": d1["id"], "quantity": 2}, {"dish_id": 9999, "quantity": 1}]},
        )
        assert r.status_code == 404
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_NOT_FOUND"
        assert api.get(f"/dishes/{d1['id']}").json()["stock"] == 10


class TestReq10OrderOwnership:
    def test_positive_owner_and_staff_can_view_order(self, api, sv1_headers, staff_headers, create_dish, order):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])

        r_owner = api.get(f"/orders/{created['id']}", headers=sv1_headers)
        assert r_owner.status_code == 200
        validate(r_owner.json(), ORDER)
        assert r_owner.json()["id"] == created["id"]

        r_staff = api.get(f"/orders/{created['id']}", headers=staff_headers)
        assert r_staff.status_code == 200
        validate(r_staff.json(), ORDER)
        assert r_staff.json()["id"] == created["id"]

    def test_negative_other_student_forbidden(self, api, sv1_headers, sv2_headers, create_dish, order):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        r = api.get(f"/orders/{created['id']}", headers=sv2_headers)
        assert r.status_code == 403
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "FORBIDDEN"

    def test_negative_no_token_returns_401(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        r = api.get(f"/orders/{created['id']}")
        assert r.status_code == 401
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "UNAUTHORIZED"

    def test_negative_not_found_returns_404(self, api, sv1_headers):
        r = api.get("/orders/9999", headers=sv1_headers)
        assert r.status_code == 404
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "ORDER_NOT_FOUND"


class TestReq11Cancel:
    def test_positive_owner_cancels_pending_and_restores_stock(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=10)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 4}])
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 6

        r = api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers)
        assert r.status_code == 200
        validate(r.json(), ORDER)
        assert r.json()["status"] == "CANCELLED"
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 10

    def test_negative_cancel_twice_returns_409_no_double_restore(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=10)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 3}])
        assert api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers).status_code == 200

        r2 = api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers)
        assert r2.status_code == 409
        validate(r2.json(), ERROR)
        assert r2.json()["error"]["code"] == "INVALID_STATUS"
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 10

    def test_negative_cancel_preparing_order_returns_409(
        self, api, sv1_headers, staff_headers, create_dish, order
    ):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 2}])
        assert api.patch(
            f"/orders/{created['id']}/status", headers=staff_headers, json={"status": "PREPARING"}
        ).status_code == 200

        r = api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers)
        assert r.status_code == 409
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_STATUS"
        assert api.get(f"/orders/{created['id']}", headers=sv1_headers).json()["status"] == "PREPARING"
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 3

    def test_negative_other_student_cannot_cancel_returns_403(
        self, api, sv1_headers, sv2_headers, create_dish, order
    ):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 2}])
        r = api.post(f"/orders/{created['id']}/cancel", headers=sv2_headers)
        assert r.status_code == 403
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "FORBIDDEN"
        assert api.get(f"/orders/{created['id']}", headers=sv1_headers).json()["status"] == "PENDING"
        assert api.get(f"/dishes/{dish['id']}").json()["stock"] == 3

    def test_negative_staff_cannot_cancel_student_order_returns_403(
        self, api, sv1_headers, staff_headers, create_dish, order
    ):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        r = api.post(f"/orders/{created['id']}/cancel", headers=staff_headers)
        assert r.status_code == 403
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "FORBIDDEN"

    def test_negative_no_token_returns_401(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        r = api.post(f"/orders/{created['id']}/cancel")
        assert r.status_code == 401
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "UNAUTHORIZED"


class TestReq12StatusAndContract:
    def test_positive_staff_transitions_pending_to_done(
        self, api, sv1_headers, staff_headers, create_dish, order
    ):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])

        r1 = api.patch(f"/orders/{created['id']}/status", headers=staff_headers, json={"status": "PREPARING"})
        assert r1.status_code == 200
        validate(r1.json(), ORDER)
        assert r1.json()["status"] == "PREPARING"

        r2 = api.patch(f"/orders/{created['id']}/status", headers=staff_headers, json={"status": "DONE"})
        assert r2.status_code == 200
        validate(r2.json(), ORDER)
        assert r2.json()["status"] == "DONE"

    @pytest.mark.parametrize(
        "start_status, target_status",
        [
            ("PENDING", "DONE"),
            ("PREPARING", "PENDING"),
            ("DONE", "PREPARING"),
            ("CANCELLED", "PREPARING"),
        ],
    )
    def test_negative_invalid_status_transitions_return_409(
        self, api, sv1_headers, staff_headers, create_dish, order, start_status, target_status
    ):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        oid = created["id"]

        if start_status == "PREPARING":
            assert api.patch(f"/orders/{oid}/status", headers=staff_headers, json={"status": "PREPARING"}).status_code == 200
        elif start_status == "DONE":
            assert api.patch(f"/orders/{oid}/status", headers=staff_headers, json={"status": "PREPARING"}).status_code == 200
            assert api.patch(f"/orders/{oid}/status", headers=staff_headers, json={"status": "DONE"}).status_code == 200
        elif start_status == "CANCELLED":
            assert api.post(f"/orders/{oid}/cancel", headers=sv1_headers).status_code == 200

        r = api.patch(f"/orders/{oid}/status", headers=staff_headers, json={"status": target_status})
        assert r.status_code == 409
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_TRANSITION"
        assert api.get(f"/orders/{oid}", headers=staff_headers).json()["status"] == start_status

    @pytest.mark.parametrize("payload", [{}, {"status": None}])
    def test_negative_empty_or_null_status_on_done_order_returns_409(
        self, api, sv1_headers, staff_headers, create_dish, order, payload
    ):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        oid = created["id"]
        assert api.patch(f"/orders/{oid}/status", headers=staff_headers, json={"status": "PREPARING"}).status_code == 200
        assert api.patch(f"/orders/{oid}/status", headers=staff_headers, json={"status": "DONE"}).status_code == 200

        r = api.patch(f"/orders/{oid}/status", headers=staff_headers, json=payload)
        assert r.status_code == 409
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_TRANSITION"

    def test_negative_student_cannot_change_status_returns_403(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        r = api.patch(f"/orders/{created['id']}/status", headers=sv1_headers, json={"status": "PREPARING"})
        assert r.status_code == 403
        validate(r.json(), ERROR)
        assert api.get(f"/orders/{created['id']}", headers=sv1_headers).json()["status"] == "PENDING"

    def test_negative_no_token_cannot_change_status_returns_401(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=5)
        created = order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        r = api.patch(f"/orders/{created['id']}/status", json={"status": "PREPARING"})
        assert r.status_code == 401
        validate(r.json(), ERROR)

    @pytest.mark.parametrize(
        "path, use_auth",
        [
            ("/dishes", False),
            ("/dishes/9999", False),
            ("/dishes/abc", False),
            ("/dishes?limit=abc", False),
            ("/orders/9999", True),
        ],
    )
    def test_edge_json_fast_no_traceback_no_5xx(self, api, sv1_headers, path, use_auth):
        headers = sv1_headers if use_auth else {}
        t0 = time.perf_counter()
        r = api.get(path, headers=headers)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert "application/json" in r.headers.get("Content-Type", "")
        assert elapsed_ms < 500
        assert "Traceback" not in r.text
        assert r.status_code < 500
