"""Cấu hình chung cho test EduCanteen API: base URL, client có timeout, token, dữ liệu tự tạo và tự dọn."""
import itertools
import os
import pytest
import requests

BASE_URL = os.environ.get("API_BASE", "http://127.0.0.1:8000")
TIMEOUT = 5
_dish_seq = itertools.count(1)


class ApiClient(requests.Session):
    """requests.Session gắn sẵn base URL và timeout."""

    def request(self, method, path, **kwargs):
        kwargs.setdefault("timeout", TIMEOUT)
        return super().request(method, BASE_URL + path, **kwargs)


@pytest.fixture(scope="session")
def api():
    with ApiClient() as client:
        yield client


def account(role):
    email, password = os.environ.get(f"{role}_EMAIL"), os.environ.get(f"{role}_PASSWORD")
    if not email or not password:
        pytest.exit(f"Chưa đặt biến môi trường {role}_EMAIL / {role}_PASSWORD")
    return {"email": email, "password": password}


def bearer(api, role):
    r = api.post("/auth/login", json=account(role))
    assert r.status_code == 200, f"Không đăng nhập được {role}: {r.text}"
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def staff_headers(api):
    return bearer(api, "STAFF")


@pytest.fixture(scope="session")
def sv1_headers(api):
    return bearer(api, "SV1")


@pytest.fixture(scope="session")
def sv2_headers(api):
    return bearer(api, "SV2")


def dish_payload(**changes):
    """Trả về body tạo món hợp lệ, mỗi lần gọi một tên món mới."""
    return {
        "name": f"Món test {next(_dish_seq)}",
        "category": "RICE",
        "price": 25_000,
        "stock": 10,
        **changes,
    }


@pytest.fixture
def create_dish(api, staff_headers):
    """Tạo món qua API để test và tự DELETE dọn sạch sau khi test xong."""
    created_ids = []

    def _make(**changes):
        r = api.post("/dishes", headers=staff_headers, json=dish_payload(**changes))
        assert r.status_code == 201, f"Không tạo được món test: {r.status_code} {r.text}"
        dish = r.json()
        created_ids.append(dish["id"])
        return dish

    yield _make

    for did in created_ids:
        api.delete(f"/dishes/{did}", headers=staff_headers)


@pytest.fixture
def order(api):
    """Tạo đơn hàng qua API và tự hủy các đơn còn PENDING sau khi test xong."""
    created = []

    def _make(headers, items=None):
        payload = {"items": items if items is not None else [{"dish_id": 1, "quantity": 1}]}
        r = api.post("/orders", headers=headers, json=payload)
        assert r.status_code == 201, f"Không tạo được đơn test: {r.status_code} {r.text}"
        data = r.json()
        created.append((data["id"], headers))
        return data

    yield _make

    for oid, owner_headers in created:
        api.post(f"/orders/{oid}/cancel", headers=owner_headers)
