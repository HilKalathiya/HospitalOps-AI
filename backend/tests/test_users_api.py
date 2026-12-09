"""User administration endpoint tests (in-memory repository)."""

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user, get_user_repository
from app.main import app
from app.models.user import Role, UserDocument


class FakeRepo:
    def __init__(self, users: list[UserDocument]) -> None:
        self.users = {u.user_id: u for u in users}

    async def list_users(self):
        return sorted(self.users.values(), key=lambda u: u.name)

    async def find_by_email(self, email):
        return next((u for u in self.users.values() if u.email == email), None)

    async def find_by_user_id(self, user_id):
        return self.users.get(user_id)

    async def create_user(self, user):
        self.users[user.user_id] = user
        return user

    async def update_fields(self, user_id, fields):
        u = self.users[user_id]
        self.users[user_id] = u.model_copy(update=fields)
        return self.users[user_id]


def _user(uid: str, role: Role, email: str | None = None) -> UserDocument:
    return UserDocument(user_id=uid, email=email or f"{uid}@x.test", name=uid.title(), password_hash="h", role=role)


ADMIN = _user("admin", Role.ADMIN)
DOCTOR = _user("doc", Role.DOCTOR)


def _client(current: UserDocument, repo: FakeRepo) -> TestClient:
    app.dependency_overrides[get_current_user] = lambda: current
    app.dependency_overrides[get_user_repository] = lambda: repo
    return TestClient(app)


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_list_users_hides_password_hash_and_adds_permissions():
    r = _client(ADMIN, FakeRepo([ADMIN, DOCTOR])).get("/api/v1/users")
    assert r.status_code == 200
    body = r.json()
    assert [u["user_id"] for u in body] == ["admin", "doc"]
    assert all("password_hash" not in u for u in body)
    assert "users.manage" in body[0]["permissions"]


def test_doctor_cannot_list_users():
    r = _client(DOCTOR, FakeRepo([ADMIN, DOCTOR])).get("/api/v1/users")
    assert r.status_code == 403


def test_create_user_and_reject_duplicate_email():
    repo = FakeRepo([ADMIN])
    c = _client(ADMIN, repo)
    payload = {"email": "New@x.test", "name": "New", "password": "longenough1", "role": "DOCTOR", "department_id": "ICU"}
    r = c.post("/api/v1/users", json=payload)
    assert r.status_code == 201
    assert r.json()["email"] == "new@x.test"
    stored = next(u for u in repo.users.values() if u.email == "new@x.test")
    assert stored.password_hash != "longenough1"
    assert c.post("/api/v1/users", json=payload).status_code == 409


def test_admin_can_deactivate_others_but_not_self():
    repo = FakeRepo([ADMIN, DOCTOR])
    c = _client(ADMIN, repo)
    r = c.patch("/api/v1/users/doc", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert c.patch("/api/v1/users/admin", json={"is_active": False}).status_code == 400
    assert c.patch("/api/v1/users/admin", json={"role": "DOCTOR"}).status_code == 400
    assert c.patch("/api/v1/users/missing", json={"is_active": False}).status_code == 404
