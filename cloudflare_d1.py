import secrets

from app import DatabaseIntegrityError


def _run_sync(promise):
    from pyodide.ffi import run_sync

    return run_sync(promise)


def _to_python(value):
    convert = getattr(value, "to_py", None)
    return convert() if callable(convert) else value


def _field(value, name, default=None):
    value = _to_python(value)
    if isinstance(value, dict):
        return value.get(name, default)
    try:
        return value[name]
    except (KeyError, TypeError, IndexError):
        return getattr(value, name, default)


class D1Row:
    def __init__(self, value):
        self._value = _to_python(value)

    def __getitem__(self, key):
        return _field(self._value, key)

    def keys(self):
        return self._value.keys()


class D1Cursor:
    def __init__(self, result):
        self._meta = _field(result, "meta", {}) or {}
        self._rows = [
            D1Row(row)
            for row in (_to_python(_field(result, "results", [])) or [])
        ]
        self.rowcount = _field(self._meta, "changes", 0)
        self.lastrowid = _field(self._meta, "last_row_id")

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class D1Database:
    def __init__(self, binding, run_sync=_run_sync):
        self._binding = binding
        self._run_sync = run_sync

    def _statement(self, sql, parameters):
        statement = self._binding.prepare(sql)
        return statement.bind(*parameters) if parameters else statement

    def execute(self, sql, parameters=()):
        try:
            result = self._run_sync(self._statement(sql, parameters).run())
        except Exception as error:
            if "UNIQUE constraint failed" in str(error):
                raise DatabaseIntegrityError(str(error)) from error
            raise
        return D1Cursor(result)

    def executemany(self, sql, parameter_sets):
        statements = [
            self._statement(sql, parameters) for parameters in parameter_sets
        ]
        if not statements:
            return D1Cursor({})
        results = self._run_sync(self._binding.batch(statements))
        return D1Cursor(list(_to_python(results))[-1])

    def batch(self, statements):
        prepared = [
            self._statement(sql, parameters) for sql, parameters in statements
        ]
        results = self._run_sync(self._binding.batch(prepared))
        return [D1Cursor(result) for result in _to_python(results)]

    def place_order(self, user_id, total, name, address, created_at, items):
        order_id = secrets.randbelow((1 << 52) - 1) + 1
        stock_checks = " AND ".join(
            "EXISTS (SELECT 1 FROM products WHERE id = ? AND stock >= ?)"
            for _item in items
        )
        order_parameters = [
            order_id,
            user_id,
            total,
            name,
            address,
            created_at,
        ]
        for item in items:
            order_parameters.extend((item["product"]["id"], item["quantity"]))

        statements = [
            (
                f"""INSERT INTO orders
                    (id, user_id, total, status, customer_name, delivery_address, created_at)
                    SELECT ?, ?, ?, 'Confirmed', ?, ?, ?
                    WHERE {stock_checks}""",
                tuple(order_parameters),
            )
        ]
        for item in items:
            product = item["product"]
            quantity = item["quantity"]
            statements.extend(
                [
                    (
                        """UPDATE products SET stock = stock - ?
                           WHERE id = ? AND stock >= ?
                           AND EXISTS (SELECT 1 FROM orders WHERE id = ?)""",
                        (quantity, product["id"], quantity, order_id),
                    ),
                    (
                        """INSERT INTO order_items
                           (order_id, product_id, quantity, unit_price)
                           SELECT ?, ?, ?, ?
                           WHERE EXISTS (SELECT 1 FROM orders WHERE id = ?)""",
                        (
                            order_id,
                            product["id"],
                            quantity,
                            product["price"],
                            order_id,
                        ),
                    ),
                ]
            )

        results = self.batch(statements)
        if results[0].rowcount != 1:
            raise ValueError("An item is no longer available in that quantity.")
        if any(result.rowcount != 1 for result in results[1:]):
            raise RuntimeError(
                "The order batch completed with inconsistent inventory changes."
            )
        return order_id

    def commit(self):
        return None

    def close(self):
        return None
