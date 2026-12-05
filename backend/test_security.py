import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from auth import ALGORITHM, SECRET_KEY, create_access_token
from database import SessionLocal
from main import app
from models import Order, User


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_validation_does_not_echo_credentials(self):
        marker = "sensitive-test-value"
        response = self.client.post("/login", json={
            "email": "buyer@example.com", "password": {"invalid": marker},
        })
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(marker, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")

    def test_cors_allows_configured_origin_only(self):
        for origin, expected in [("http://localhost:5173", "http://localhost:5173"),
                                 ("https://unrelated.example", None)]:
            response = self.client.options("/login", headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization",
            })
            self.assertEqual(response.headers.get("access-control-allow-origin"), expected)

    def test_bearer_token_cannot_read_another_buyers_order(self):
        owner, other, order_id = self.create_users_and_order()
        url = f"/orders/{order_id}"
        self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.get(url, headers=other).status_code, 404)
        self.assertEqual(self.client.get(url, headers=owner).status_code, 200)

    def test_registration_does_not_accept_passwords_bcrypt_would_truncate(self):
        response = self.client.post("/register", json={
            "email": "buyer@example.com", "password": "é" * 37,
        })
        self.assertEqual(response.status_code, 422)

    def test_api_rejects_tokens_with_wrong_signing_key_or_expiry(self):
        now = datetime.now(timezone.utc)
        for key, claims in (
            ("a-different-local-test-key-for-verification", {"exp": now + timedelta(minutes=1)}),
            (SECRET_KEY, {"exp": now - timedelta(minutes=1)}),
            (SECRET_KEY, {}),
        ):
            token = jwt.encode({"sub": "1", **claims}, key, algorithm=ALGORITHM)
            response = self.client.get("/me", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(response.status_code, 401)

    def test_chat_requires_allowed_origin_and_a_socket_token(self):
        owner, _, _ = self.create_users_and_order()
        origin = {"Origin": "http://localhost:5173"}
        response = self.client.post("/chat/socket-token", headers=owner)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        token = response.json()["token"]
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(
                "/ws/chat", headers={"Origin": "https://unrelated.example"},
                subprotocols=["zellers-chat", token],
            ):
                pass
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(
                "/ws/chat", headers=origin.copy(),
                subprotocols=["zellers-chat", owner["Authorization"].split()[1]],
            ):
                pass
        with self.client.websocket_connect(
            "/ws/chat", headers=origin.copy(), subprotocols=["zellers-chat", token],
        ) as socket:
            self.assertEqual(socket.accepted_subprotocol, "zellers-chat")

    @staticmethod
    def create_users_and_order():
        suffix = uuid4().hex
        with SessionLocal() as db:
            users = [User(email=f"security-{i}-{suffix}@example.com", hashed_password="unused") for i in range(2)]
            db.add_all(users)
            db.flush()
            order = Order(user_id=users[0].id, total_amount=100)
            db.add(order)
            db.commit()
            headers = []
            for user in users:
                token = create_access_token({"sub": str(user.id), "user_id": user.id})
                headers.append({"Authorization": f"Bearer {token}"})
            return *headers, order.id
