import re
import tempfile
import unittest
from pathlib import Path

from app import classify_sentiment, classify_support_intent, create_app, forecast_sales


class EcommerceAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-key",
                "DATABASE": str(Path(self.temp_dir.name) / "test.sqlite"),
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def register(self):
        return self.post(
            "/register", {"phone": "+1 (555) 123-4567", "password": "correct-horse"},
            follow_redirects=True,
        )

    def post(self, path, data=None, **kwargs):
        response = self.client.get("/")
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        payload = dict(data or {})
        payload["csrf_token"] = match.group(1).decode("ascii")
        return self.client.post(path, data=payload, **kwargs)

    def test_homepage_and_related_term_search(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("₹7,367.08".encode("utf-8"), response.data)
        self.assertNotIn(b"$", response.data)
        results = self.client.get("/?q=wireless%20music")
        self.assertEqual(results.status_code, 200)
        self.assertIn(b"AeroTune Wireless Headphones", results.data)

    def test_mobile_registration_cart_checkout_and_order_history(self):
        add_response = self.post("/cart/add/1", {"quantity": "2"})
        self.assertEqual(add_response.status_code, 302)
        self.assertEqual(self.client.get("/checkout").status_code, 302)
        response = self.register()
        self.assertEqual(response.status_code, 200)
        checkout_response = self.post(
            "/checkout",
            {"name": "Demo Customer", "address": "123 Sample Street"},
            follow_redirects=True,
        )
        self.assertEqual(checkout_response.status_code, 200)
        self.assertIn(b"No payment was collected", checkout_response.data)
        orders_response = self.client.get("/orders")
        self.assertIn(b"Order #1", orders_response.data)
        with self.app.app_context():
            from app import get_db

            stock = get_db().execute("SELECT stock FROM products WHERE id = 1").fetchone()["stock"]
            self.assertEqual(stock, 22)

    def test_cart_item_can_be_removed(self):
        self.post("/cart/add/1", {"quantity": "1"})
        response = self.post("/cart/remove/1", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Your cart is waiting", response.data)

    def test_sentiment_and_sales_forecast(self):
        self.assertEqual(classify_sentiment("Excellent quality, I love this great product"), "positive")
        self.assertEqual(classify_sentiment("Poor quality, terrible and disappointing"), "negative")
        forecast = forecast_sales([10, 20, 30])
        self.assertEqual(forecast, [40.0, 50.0, 60.0])

    def test_support_chatbot_classifies_intents_and_keeps_history_session_scoped(self):
        self.assertEqual(classify_support_intent("Can you track my package?"), "order")
        self.assertEqual(classify_support_intent("I want a refund"), "returns")
        self.assertEqual(classify_support_intent("Do you charge my card?"), "checkout")
        self.assertEqual(classify_support_intent("hello"), "greeting")
        self.assertIsNone(classify_support_intent("what is the weather tomorrow"))

        response = self.post("/support", {"message": "Do you charge my card?"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"does not collect payment", response.data)
        self.assertIn(b"Do you charge my card?", self.client.get("/support").data)

        other_client = self.app.test_client()
        other_response = other_client.get("/support")
        self.assertNotIn(b"Do you charge my card?", other_response.data)

    def test_order_history_requires_login_and_other_users_cannot_read_orders(self):
        response = self.client.get("/orders")
        self.assertEqual(response.status_code, 302)
        self.register()
        self.assertEqual(self.client.get("/orders/999").status_code, 404)

    def test_post_rejects_missing_and_invalid_csrf_tokens(self):
        missing_token = self.client.post("/support", data={"message": "Hello"})
        self.assertEqual(missing_token.status_code, 400)

        response = self.client.get("/")
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        invalid_token = match.group(1).decode("ascii") + "invalid"
        rejected = self.client.post(
            "/support",
            data={"message": "Hello", "csrf_token": invalid_token},
        )
        self.assertEqual(rejected.status_code, 400)


if __name__ == "__main__":
    unittest.main()
