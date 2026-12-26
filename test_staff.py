"""API test REQ-04 đến REQ-07: đăng nhập, phân quyền STAFF, tạo/sửa/xóa món."""
import pytest
from jsonschema import validate

from conftest import account, dish_payload
from schemas import DISH, ERROR, LOGIN


class TestReq04Login:
    @pytest.mark.parametrize("role, expected_role", [("STAFF", "STAFF"), ("SV1", "STUDENT")])
    def test_positive_login_by_role(self, api, role, expected_role):
        r = api.post("/auth/login", json=account(role))
        assert r.status_code == 200
        body = r.json()
        validate(body, LOGIN)
        assert body["role"] == expected_role

    def test_negative_wrong_password_returns_401(self, api):
        r = api.post("/auth/login", json={**account("SV1"), "password": "sai"})
        assert r.status_code == 401
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "INVALID_CREDENTIALS"

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"email": "sv01@edu.vn"},
            {"password": "abc"},
            {"email": 123, "password": "abc"},
            {"email": "sv01@edu.vn", "password": None},
        ],
    )
    def test_negative_missing_or_wrong_type_returns_422(self, api, payload):
        r = api.post("/auth/login", json=payload)
        assert r.status_code == 422
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "VALIDATION_ERROR"

    def test_edge_lockout_after_3_wrong_attempts(self, api):
        sv3 = account("SV3")
        for _ in range(3):
            r = api.post("/auth/login", json={**sv3, "password": "sai"})
            assert r.status_code == 401
        r_locked = api.post("/auth/login", json=sv3)
        assert r_locked.status_code == 429
        validate(r_locked.json(), ERROR)
        assert r_locked.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"


class TestReq05StaffOnly:
    @pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer token-sai"}])
    @pytest.mark.parametrize(
        "method, path, kwargs",
        [
            ("POST", "/dishes", {"json": {"name": "Món lậu", "category": "RICE", "price": 20000, "stock": 5}}),
            ("PATCH", "/dishes/1", {"json": {"price": 99000}}),
            ("DELETE", "/dishes/1", {}),
        ],
    )
    def test_negative_missing_or_invalid_token_returns_401(self, api, headers, method, path, kwargs):
        before = api.get("/dishes/1").json()
        r = api.request(method, path, headers=headers, **kwargs)
        assert r.status_code == 401
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "UNAUTHORIZED"
        assert api.get("/dishes/1").json() == before

    def test_negative_student_forbidden_and_state_unchanged(self, api, sv1_headers, create_dish):
        dish = create_dish(price=30_000)
        did = dish["id"]
        total_before = api.get("/dishes").json()["total"]

        r_post = api.post("/dishes", headers=sv1_headers, json=dish_payload())
        assert r_post.status_code == 403
        validate(r_post.json(), ERROR)
        assert api.get("/dishes").json()["total"] == total_before

        r_patch = api.patch(f"/dishes/{did}", headers=sv1_headers, json={"price": 50_000})
        assert r_patch.status_code == 403
        validate(r_patch.json(), ERROR)
        assert api.get(f"/dishes/{did}").json()["price"] == 30_000

        r_del = api.delete(f"/dishes/{did}", headers=sv1_headers)
        assert r_del.status_code == 403
        validate(r_del.json(), ERROR)
        assert api.get(f"/dishes/{did}").status_code == 200


class TestReq06CreateDish:
    def test_positive_create_dish_returns_201_and_location(self, api, staff_headers):
        # Arrange: chuẩn bị dữ liệu món hợp lệ
        payload = dish_payload()
        # Act: gửi đúng 1 request HTTP tạo món bằng token STAFF
        r = api.post("/dishes", headers=staff_headers, json=payload)
        # Assert: kiểm tra status, schema, header Location, giá trị và GET lại
        assert r.status_code == 201                                   # Lớp 1: Status
        body = r.json()
        try:
            validate(body, DISH)                                      # Lớp 4: JSON Schema
            assert r.headers.get("Location") == f"/dishes/{body['id']}"  # Lớp 2: Header (Location)
            assert body["name"] == payload["name"]                    # Lớp 3: Giá trị
            assert api.get(r.headers["Location"]).status_code == 200  # Kiểm state (GET lại)
        finally:
            api.delete(f"/dishes/{body['id']}", headers=staff_headers)

    @pytest.mark.parametrize(
        "overrides",
        [
            {"name": "AB"},
            {"name": "B" * 60},
            {"price": 1_000},
            {"price": 200_000},
            {"stock": 0},
            {"stock": 500},
        ],
    )
    def test_edge_valid_boundaries(self, api, staff_headers, overrides):
        r = api.post("/dishes", headers=staff_headers, json=dish_payload(**overrides))
        assert r.status_code == 201
        body = r.json()
        try:
            validate(body, DISH)
            for k, v in overrides.items():
                assert body[k] == v
        finally:
            api.delete(f"/dishes/{body['id']}", headers=staff_headers)

    @pytest.mark.parametrize(
        "field, bad_value",
        [
            ("name", "A"),
            ("name", "A" * 61),
            ("name", "   "),
            ("name", 123),
            ("category", "SOUP"),
            ("category", "rice"),
            ("price", 0),
            ("price", 1_500),
            ("price", 201_000),
            ("price", True),
            ("price", "10000"),
            ("stock", -1),
            ("stock", 501),
            ("stock", 1.5),
            ("stock", False),
        ],
    )
    def test_negative_invalid_fields_return_422(self, api, staff_headers, field, bad_value):
        r = api.post("/dishes", headers=staff_headers, json=dish_payload(**{field: bad_value}))
        assert r.status_code == 422
        body = r.json()
        validate(body, ERROR)
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert body["error"].get("field") == field

    @pytest.mark.parametrize("missing", ["name", "category", "price", "stock"])
    def test_negative_missing_required_field_returns_422(self, api, staff_headers, missing):
        payload = dish_payload()
        payload.pop(missing)
        r = api.post("/dishes", headers=staff_headers, json=payload)
        assert r.status_code == 422
        body = r.json()
        validate(body, ERROR)
        assert body["error"].get("field") == missing

    def test_negative_duplicate_name_returns_409(self, api, staff_headers, create_dish):
        existing = create_dish()
        dup = dish_payload(name=f"  {existing['name'].lower()}  ")
        r = api.post("/dishes", headers=staff_headers, json=dup)
        assert r.status_code == 409
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DUPLICATE_NAME"

    def test_negative_invalid_json_returns_400(self, api, staff_headers):
        r = api.post(
            "/dishes",
            headers={**staff_headers, "Content-Type": "application/json"},
            data="{json-hong",
        )
        assert r.status_code == 400
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "INVALID_JSON"

    def test_negative_wrong_content_type_returns_415(self, api, staff_headers):
        r = api.post(
            "/dishes",
            headers={**staff_headers, "Content-Type": "text/plain"},
            data="name=abc",
        )
        assert r.status_code == 415
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


class TestReq07UpdateDeleteDish:
    def test_positive_patch_partial_keeps_other_fields(self, api, staff_headers, create_dish):
        dish = create_dish(price=30_000, stock=10)
        r = api.patch(f"/dishes/{dish['id']}", headers=staff_headers, json={"price": 35_000})
        assert r.status_code == 200
        body = r.json()
        validate(body, DISH)
        assert body["price"] == 35_000
        assert body["stock"] == 10
        assert body["name"] == dish["name"]

    def test_negative_patch_invalid_price_returns_422(self, api, staff_headers, create_dish):
        dish = create_dish(price=30_000)
        r = api.patch(f"/dishes/{dish['id']}", headers=staff_headers, json={"price": 1_500})
        assert r.status_code == 422
        validate(r.json(), ERROR)
        assert r.json()["error"].get("field") == "price"
        assert api.get(f"/dishes/{dish['id']}").json()["price"] == 30_000

    def test_negative_patch_non_existent_returns_404(self, api, staff_headers):
        r = api.patch("/dishes/9999", headers=staff_headers, json={"price": 20_000})
        assert r.status_code == 404
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_NOT_FOUND"

    def test_positive_delete_returns_204_then_404(self, api, staff_headers, create_dish):
        dish = create_dish()
        r = api.delete(f"/dishes/{dish['id']}", headers=staff_headers)
        assert r.status_code == 204
        assert r.text == ""
        assert api.get(f"/dishes/{dish['id']}").status_code == 404

    def test_negative_delete_non_existent_returns_404(self, api, staff_headers):
        r = api.delete("/dishes/9999", headers=staff_headers)
        assert r.status_code == 404
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_NOT_FOUND"

    def test_negative_delete_dish_in_pending_order_returns_409(
        self, api, staff_headers, sv1_headers, create_dish, order
    ):
        dish = create_dish(stock=5)
        order(sv1_headers, [{"dish_id": dish["id"], "quantity": 1}])
        r = api.delete(f"/dishes/{dish['id']}", headers=staff_headers)
        assert r.status_code == 409
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_IN_USE"
