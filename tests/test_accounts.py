"""Staff accounts: invite, join, sign in, roles, password reset (fake models, temp database)."""
from fastapi.testclient import TestClient

from healthcare_rag.api import create_app
from healthcare_rag.generation import RAGAnswerer
from healthcare_rag.monitoring import QueryLogger

from test_generation import SOURCES, FakeLLM, FakeRetriever

PW = "correct-horse-42"


def make_app(tmp_path, api_key=""):
    (tmp_path / "processed").mkdir(exist_ok=True)
    return create_app(answerer=RAGAnswerer(FakeRetriever(SOURCES), FakeLLM("DASH limits sodium [1].")),
                      api_key=api_key, processed_dir=tmp_path / "processed", accounts_db=tmp_path / "accounts.db",
                      logger=QueryLogger(log_dir=tmp_path / "logs", enabled=True))


def join(client, code, email, name="Sara"):
    return client.post("/auth/join", json={"code": code, "email": email, "name": name, "password": PW})


def test_sign_in_is_required_and_first_admin_joins_by_invite(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as client:
        assert client.post("/ask", json={"question": "sodium?"}).status_code == 401
        assert client.get("/config").json() == {"accounts": True, "needs_first_admin": True}
        code = app.state.accounts.first_admin_invite()
        assert client.get(f"/auth/invite/{code}").json() == {"state": "valid", "role": "admin"}
        assert join(client, code, "admin@clinic.test").json()["role"] == "admin"
        assert client.post("/ask", json={"question": "sodium?"}).status_code == 200
        assert client.get("/stats").status_code == 200
        assert join(client, code, "other@clinic.test").status_code == 400       # a code works once


def test_staff_cannot_use_admin_pages_and_weak_passwords_are_refused(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as admin, TestClient(app) as staff:
        join(admin, app.state.accounts.first_admin_invite(), "admin@clinic.test")
        code = admin.post("/admin/invites", json={"role": "staff"}).json()["code"]
        weak = staff.post("/auth/join", json={"code": code, "email": "s@clinic.test", "name": "S", "password": "short"})
        assert weak.status_code == 422
        assert join(staff, code, "s@clinic.test").json()["role"] == "staff"
        assert staff.get("/admin/users").status_code == 403
        assert staff.get("/stats").status_code == 403
        note = {"files": ("note.txt", b"Staff must not be able to add this.", "text/plain")}
        assert staff.post("/documents", files=note).status_code == 403      # the shared library is admin-only
        assert staff.post("/ask", json={"question": "sodium?"}).status_code == 200
        assert len(admin.get("/admin/users").json()) == 2


def test_login_logout_and_last_admin_is_protected(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as client:
        me = join(client, app.state.accounts.first_admin_invite(), "admin@clinic.test").json()
        client.post("/auth/logout")
        assert client.get("/auth/me").status_code == 401
        assert client.post("/auth/login", json={"email": "admin@clinic.test", "password": "wrong-password-1"}).status_code == 401
        assert client.post("/auth/login", json={"email": "ADMIN@clinic.test", "password": PW}).status_code == 200
        assert client.patch(f"/admin/users/{me['id']}", json={"active": False}).status_code == 400


def test_password_reset_goes_through_the_admin(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as admin, TestClient(app) as staff:
        join(admin, app.state.accounts.first_admin_invite(), "admin@clinic.test")
        join(staff, admin.post("/admin/invites", json={}).json()["code"], "s@clinic.test")
        staff.post("/auth/logout")
        assert staff.post("/auth/reset-request", json={"email": "s@clinic.test"}).status_code == 200
        assert staff.post("/auth/reset-request", json={"email": "nobody@clinic.test"}).status_code == 200
        (request,) = admin.get("/admin/resets").json()
        code = admin.post(f"/admin/resets/{request['id']}/approve").json()["code"]
        new = "another-horse-77"
        assert staff.post("/auth/reset", json={"email": "s@clinic.test", "code": "RS-AAAA-AAAA", "password": new}).status_code == 400
        assert staff.post("/auth/reset", json={"email": "s@clinic.test", "code": code, "password": new}).status_code == 200
        assert staff.post("/auth/login", json={"email": "s@clinic.test", "password": new}).status_code == 200


def test_api_key_still_works_for_scripts(tmp_path):
    with TestClient(make_app(tmp_path, api_key="k")) as client:
        assert client.post("/ask", json={"question": "sodium?"}, headers={"X-API-Key": "k"}).status_code == 200
        assert client.post("/ask", json={"question": "sodium?"}, headers={"X-API-Key": "no"}).status_code == 401
