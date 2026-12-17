import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask, Response, request

from app import DatabaseIntegrityError, create_app
from cloudflare_d1 import D1Database
from cloudflare_session import CloudflareSessionInterface


class FakeStatement:
    def __init__(self, sql, result=None, error=None):
        self.sql = sql
        self.parameters = ()
        self.result = result
        self.error = error

    def bind(self, *parameters):
        self.parameters = parameters
        return self

    def run(self):
        if self.error:
            raise self.error
        return self.result


class FakeD1Binding:
    def __init__(self, batch_results=None):
        self.batch_results = batch_results or []
        self.statements = []

    def prepare(self, sql):
        return FakeStatement(sql)

    def batch(self, statements):
        self.statements = statements
        return self.batch_results


class CloudflareDeploymentTests(unittest.TestCase):
    def test_worker_session_saves_with_secret_after_request_context(self):
        app = Flask(__name__)
        app.config["SECRET_KEY"] = None
        session_interface = CloudflareSessionInterface()
        with app.test_request_context(
            "/",
            environ_overrides={
                "workers.env": SimpleNamespace(SECRET_KEY="worker-test-key")
            },
        ):
            session = session_interface.open_session(app, request._get_current_object())
            session["value"] = "persisted"

        response = Response()
        with patch("cloudflare_session.has_request_context", return_value=False):
            session_interface.save_session(app, session, response)
        self.assertIn("Set-Cookie", response.headers)

    def test_worker_app_does_not_initialize_ephemeral_sqlite(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / "worker.sqlite"
            with patch("app.os.urandom", side_effect=AssertionError("startup entropy")):
                app = create_app(
                    {
                        "CLOUDFLARE_WORKER": True,
                        "DATABASE": str(database),
                    }
                )
            self.assertIsNone(app.config["SECRET_KEY"])
            self.assertFalse(database.exists())

    def test_d1_cursor_maps_rows_and_metadata(self):
        binding = FakeD1Binding()
        statement = FakeStatement(
            "SELECT name FROM products",
            {
                "meta": {"changes": 0, "last_row_id": 0},
                "results": [{"name": "AeroTune"}],
            },
        )
        binding.prepare = lambda _sql: statement
        cursor = D1Database(binding, run_sync=lambda promise: promise).execute(
            "SELECT name FROM products"
        )
        self.assertEqual(cursor.fetchone()["name"], "AeroTune")
        self.assertEqual(cursor.rowcount, 0)
        self.assertEqual(cursor.lastrowid, 0)

    def test_d1_unique_constraint_uses_application_integrity_error(self):
        binding = FakeD1Binding()
        statement = FakeStatement(
            "INSERT INTO users (phone) VALUES (?)",
            error=RuntimeError("UNIQUE constraint failed: users.phone"),
        )
        binding.prepare = lambda _sql: statement
        database = D1Database(binding, run_sync=lambda promise: promise)
        with self.assertRaises(DatabaseIntegrityError):
            database.execute("INSERT INTO users (phone) VALUES (?)", ("+15551234567",))

    def test_d1_checkout_batches_order_and_inventory_updates(self):
        binding = FakeD1Binding(
            [
                {"meta": {"changes": 1}, "results": []},
                {"meta": {"changes": 1}, "results": []},
                {"meta": {"changes": 1}, "results": []},
            ]
        )
        database = D1Database(binding, run_sync=lambda promise: promise)
        order_id = database.place_order(
            1,
            7367.08,
            "Demo Customer",
            "123 Sample Street",
            "2026-12-16 12:00",
            [{"product": {"id": 1, "price": 7367.08}, "quantity": 1}],
        )
        self.assertGreater(order_id, 0)
        self.assertEqual(len(binding.statements), 3)
        self.assertIn("stock >= ?", binding.statements[0].sql)
        self.assertIn("EXISTS (SELECT 1 FROM orders", binding.statements[1].sql)
        self.assertEqual(binding.statements[0].parameters[0], order_id)

    def test_d1_checkout_rejects_unavailable_stock(self):
        binding = FakeD1Binding(
            [
                {"meta": {"changes": 0}, "results": []},
                {"meta": {"changes": 0}, "results": []},
                {"meta": {"changes": 0}, "results": []},
            ]
        )
        database = D1Database(binding, run_sync=lambda promise: promise)
        with self.assertRaisesRegex(ValueError, "no longer available"):
            database.place_order(
                1,
                7367.08,
                "Demo Customer",
                "123 Sample Street",
                "2026-12-16 12:00",
                [{"product": {"id": 1, "price": 7367.08}, "quantity": 1}],
            )

    def test_d1_migration_creates_and_seeds_catalog(self):
        migrations = sorted(
            (Path(__file__).resolve().parents[1] / "migrations").glob("*.sql")
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            connection = sqlite3.connect(Path(temp_dir) / "migration.sqlite")
            for migration in migrations:
                connection.executescript(migration.read_text(encoding="utf-8"))
            product_count = connection.execute(
                "SELECT COUNT(*) FROM products"
            ).fetchone()[0]
            active_count = connection.execute(
                "SELECT COUNT(*) FROM products WHERE is_active = 1"
            ).fetchone()[0]
            sales_count = connection.execute(
                "SELECT COUNT(*) FROM sales_history"
            ).fetchone()[0]
            self.assertEqual(product_count, 20)
            self.assertEqual(active_count, 8)
            self.assertEqual(sales_count, 12)
            self.assertEqual(
                connection.execute(
                    "SELECT price FROM products WHERE id = 1"
                ).fetchone()[0],
                7367.08,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT is_active FROM products WHERE id = 1"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT price_on_request FROM products WHERE name = 'CZ DYE NAGASH'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT revenue FROM sales_history WHERE month = '2025-01'"
                ).fetchone()[0],
                1694640,
            )
            connection.close()

    def test_local_currency_migration_converts_existing_amounts_once(self):
        migration = Path(__file__).resolve().parents[1] / "migrations" / "0001_init.sql"
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "legacy.sqlite"
            connection = sqlite3.connect(database_path)
            connection.executescript(migration.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO users (phone, password_hash) VALUES (?, ?)",
                ("+15551234567", "test-hash"),
            )
            connection.execute(
                """INSERT INTO orders
                   (user_id, total, status, customer_name, delivery_address, created_at)
                   VALUES (1, 79.99, 'Confirmed', 'Test', 'Address', '2026-12-17')"""
            )
            connection.execute(
                """INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                   VALUES (1, 1, 1, 79.99)"""
            )
            connection.commit()
            connection.close()

            create_app({"DATABASE": str(database_path), "SECRET_KEY": "test-key"})
            create_app({"DATABASE": str(database_path), "SECRET_KEY": "test-key"})

            connection = sqlite3.connect(database_path)
            self.assertEqual(
                connection.execute("SELECT price FROM products WHERE id = 1").fetchone()[0],
                7367.08,
            )
            self.assertEqual(
                connection.execute("SELECT is_active FROM products WHERE id = 1").fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute("SELECT total FROM orders WHERE id = 1").fetchone()[0],
                7367.08,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT unit_price FROM order_items WHERE id = 1"
                ).fetchone()[0],
                7367.08,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT revenue FROM sales_history WHERE month = '2025-01'"
                ).fetchone()[0],
                1694640,
            )
            connection.close()


if __name__ == "__main__":
    unittest.main()
