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
        response = self.client.get("/support")
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        if match is None:
            response = self.client.get("/register")
            match = re.search(
                rb'name="csrf_token" value="([^"]+)"', response.data
            )
        self.assertIsNotNone(match)
        payload = dict(data or {})
        payload["csrf_token"] = match.group(1).decode("ascii")
        return self.client.post(path, data=payload, **kwargs)

    def add_fixed_price_product(self):
        with self.app.app_context():
            from app import get_db

            cursor = get_db().execute(
                """INSERT INTO products
                   (name, category, price, description, stock, price_on_request, is_active)
                   VALUES ('Test Item', 'Test', 125.00, 'Checkout test item', 5, 0, 1)"""
            )
            get_db().commit()
            return cursor.lastrowid

    def test_homepage_and_related_term_search(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Price on inquiry", response.data)
        self.assertIn(b"CZ DYE NAGASH", response.data)
        self.assertNotIn("₹0.00".encode("utf-8"), response.data)
        self.assertNotIn(b"$", response.data)
        results = self.client.get("/?q=gold%20ring")
        self.assertEqual(results.status_code, 200)
        self.assertIn(b"GRI0080011", results.data)

    def test_mobile_registration_cart_checkout_and_order_history(self):
        product_id = self.add_fixed_price_product()
        add_response = self.post(f"/cart/add/{product_id}", {"quantity": "2"})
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

            stock = get_db().execute(
                "SELECT stock FROM products WHERE id = ?", (product_id,)
            ).fetchone()["stock"]
            self.assertEqual(stock, 3)

    def test_cart_item_can_be_removed(self):
        product_id = self.add_fixed_price_product()
        self.post(f"/cart/add/{product_id}", {"quantity": "1"})
        response = self.post(f"/cart/remove/{product_id}", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Your cart is waiting", response.data)

    def test_inquiry_products_cannot_be_added_to_cart_or_checked_out(self):
        self.register()
        with self.app.app_context():
            from app import get_db

            product_id = get_db().execute(
                "SELECT id FROM products WHERE name = 'CZ DYE NAGASH'"
            ).fetchone()["id"]

        response = self.post(
            f"/cart/add/{product_id}", {"quantity": "1"}, follow_redirects=True
        )
        self.assertIn(b"Price on inquiry", response.data)
        self.assertIn(b"cannot be purchased through demo checkout", response.data)
        cart_response = self.client.get("/cart")
        self.assertIn(b"Your cart is waiting", cart_response.data)
        checkout_response = self.client.get("/checkout")
        self.assertEqual(checkout_response.status_code, 302)
        self.assertEqual(checkout_response.location, "/cart")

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

        response = self.client.get("/support")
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
