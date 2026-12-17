import hmac
import math
import os
import re
import secrets
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    has_request_context,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


class DatabaseIntegrityError(Exception):
    pass


PRODUCTS = [
    ("CZ DYE NAGASH", "Gold necklaces", "Lalithaa Jewellery reference GNE09951; listed as 91.6% purity with 94.15 g net weight. Price and availability by inquiry."),
    ("GOLD NAGASH NECKLACE", "Gold necklaces", "A gold necklace listed in the Lalithaa Jewellery catalogue. Price and availability by inquiry."),
    ("Diamond Necklace and Earring Set", "Diamond jewellery", "A necklace and earring set listed in the Lalithaa Jewellery catalogue. Price and availability by inquiry."),
    ("Yellow Gold Diamond Necklace Set", "Diamond jewellery", "A yellow-gold diamond necklace set listed in the Lalithaa Jewellery catalogue. Price and availability by inquiry."),
    ("Gold Ring · GRI0080011", "Gold rings", "Lalithaa Jewellery product reference GRI0080011. Price and availability by inquiry."),
    ("Gold Ring · GRI0080022", "Gold rings", "Lalithaa Jewellery product reference GRI0080022. Price and availability by inquiry."),
    ("Gold Ring · GRI0080006", "Gold rings", "Lalithaa Jewellery product reference GRI0080006. Price and availability by inquiry."),
    ("Gold Ring · GRI0080008", "Gold rings", "Lalithaa Jewellery product reference GRI0080008. Price and availability by inquiry."),
]

LEGACY_SAMPLE_PRODUCT_NAMES = (
    "AeroTune Wireless Headphones",
    "PulseFit Smart Watch",
    "Nova Phone 128GB",
    "Everyday Laptop 14",
    "Trailblazer Backpack",
    "HydraSteel Bottle",
    "Luma Desk Lamp",
    "BrewMate Coffee Maker",
    "Focus Mechanical Keyboard",
    "SoundPod Mini Speaker",
    "MoveWell Yoga Mat",
    "SnapShot Digital Camera",
)

SALES_HISTORY = [
    ("2025-01", 1694640), ("2025-02", 1759110), ("2025-03", 1888050),
    ("2025-04", 1832790), ("2025-05", 2007780), ("2025-06", 2063040),
    ("2025-07", 2136720), ("2025-08", 2109090), ("2025-09", 2274870),
    ("2025-10", 2403810), ("2025-11", 2569590), ("2025-12", 2726160),
]

USD_TO_INR_RATE = 92.10
CURRENCY_MIGRATION_VERSION = 1
CATALOG_MIGRATION_VERSION = 2
USD_SAMPLE_PRICES = (
    79.99,
    129.00,
    549.00,
    899.00,
    64.50,
    28.00,
    42.00,
    89.95,
    74.00,
    45.00,
    35.00,
    329.00,
)

SYNONYMS = {
    "wireless": ["bluetooth", "cordless"],
    "music": ["audio", "sound", "headphones", "speaker"],
    "headset": ["headphones", "earphones"],
    "mobile": ["phone", "smartphone"],
    "notebook": ["laptop", "computer"],
    "workout": ["fitness", "exercise", "training"],
    "hydration": ["water", "bottle"],
    "travel": ["backpack", "luggage"],
    "photo": ["camera", "photography"],
}

SENTIMENT_TRAINING = [
    ("excellent quality great product love it", "positive"),
    ("works perfectly fast and reliable", "positive"),
    ("comfortable easy to use and beautiful", "positive"),
    ("great value amazing battery life", "positive"),
    ("very happy with this purchase", "positive"),
    ("arrived quickly and works as expected", "positive"),
    ("high quality and worth every penny", "positive"),
    ("fantastic sound and comfortable fit", "positive"),
    ("poor quality and disappointing", "negative"),
    ("stopped working after one day", "negative"),
    ("slow frustrating and difficult to use", "negative"),
    ("bad value waste of money", "negative"),
    ("uncomfortable and cheaply made", "negative"),
    ("battery life is terrible", "negative"),
    ("arrived damaged and does not work", "negative"),
    ("not worth the price very unhappy", "negative"),
    ("the product is okay", "neutral"),
    ("it arrived today", "neutral"),
    ("does what it says", "neutral"),
    ("average item with basic features", "neutral"),
]


def tokenize(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def train_sentiment_model():
    class_counts = Counter()
    word_counts = defaultdict(Counter)
    vocabulary = set()
    for text, label in SENTIMENT_TRAINING:
        words = tokenize(text)
        class_counts[label] += 1
        word_counts[label].update(words)
        vocabulary.update(words)
    return class_counts, word_counts, vocabulary


SENTIMENT_MODEL = train_sentiment_model()


def classify_sentiment(text):
    class_counts, word_counts, vocabulary = SENTIMENT_MODEL
    words = tokenize(text)
    if not words:
        return "neutral"
    total_samples = sum(class_counts.values())
    log_scores = {}
    for label, count in class_counts.items():
        score = math.log(count / total_samples)
        denominator = sum(word_counts[label].values()) + len(vocabulary)
        for word in words:
            score += math.log((word_counts[label][word] + 1) / denominator)
        log_scores[label] = score
    ranked = sorted(log_scores.items(), key=lambda item: item[1], reverse=True)
    if ranked[0][1] - ranked[1][1] < 0.45:
        return "neutral"
    return ranked[0][0]


SUPPORT_INTENT_TRAINING = [
    ("where is my order", "order"),
    ("can you track my package", "order"),
    ("when will my delivery arrive", "order"),
    ("check the status of my shipment", "order"),
    ("I have not received my purchase", "order"),
    ("show my latest order", "order"),
    ("how do I return this item", "returns"),
    ("I want a refund", "returns"),
    ("can I exchange my purchase", "returns"),
    ("what is your return policy", "returns"),
    ("how can I send this product back", "returns"),
    ("I need to return an order", "returns"),
    ("how do I pay for my purchase", "checkout"),
    ("is checkout secure", "checkout"),
    ("what payment methods do you accept", "checkout"),
    ("do you charge my card", "checkout"),
    ("how does the payment process work", "checkout"),
    ("is this a real purchase", "checkout"),
    ("hello", "greeting"),
    ("hello there", "greeting"),
    ("hello assistant", "greeting"),
    ("hello, can you help", "greeting"),
    ("hi there", "greeting"),
    ("good morning", "greeting"),
    ("hey assistant", "greeting"),
    ("can you help me", "greeting"),
    ("what can you do", "greeting"),
]


def train_support_intent_model():
    class_counts = Counter()
    word_counts = defaultdict(Counter)
    vocabulary = set()
    for text, label in SUPPORT_INTENT_TRAINING:
        words = tokenize(text)
        class_counts[label] += 1
        word_counts[label].update(words)
        vocabulary.update(words)
    return class_counts, word_counts, vocabulary


SUPPORT_INTENT_MODEL = train_support_intent_model()


def classify_support_intent(text):
    class_counts, word_counts, vocabulary = SUPPORT_INTENT_MODEL
    words = [word for word in tokenize(text) if word in vocabulary]
    if not words:
        return None

    total_samples = sum(class_counts.values())
    log_scores = {}
    for label, count in class_counts.items():
        score = math.log(count / total_samples)
        denominator = sum(word_counts[label].values()) + len(vocabulary)
        for word in words:
            score += math.log((word_counts[label][word] + 1) / denominator)
        log_scores[label] = score

    maximum = max(log_scores.values())
    probabilities = {
        label: math.exp(score - maximum) for label, score in log_scores.items()
    }
    probability_total = sum(probabilities.values())
    intent, probability = max(
        (
            (label, score / probability_total)
            for label, score in probabilities.items()
        ),
        key=lambda item: item[1],
    )
    return intent if probability >= 0.55 else None


def create_app(test_config=None):
    cloudflare_worker = bool(test_config and test_config.get("CLOUDFLARE_WORKER"))
    app = Flask(
        __name__,
        instance_relative_config=True,
        static_folder=None if cloudflare_worker else "static",
    )
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY")
        or (None if cloudflare_worker else os.urandom(32)),
        DATABASE=os.environ.get(
            "DATABASE_PATH", str(Path(app.instance_path) / "ecommerce.sqlite")
        ),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        MAX_CONTENT_LENGTH=1 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    if not cloudflare_worker:
        init_db(app)

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.context_processor
    def template_helpers():
        return {
            "current_user": get_current_user(),
            "money": lambda value: f"₹{value:,.2f}",
            "csrf_token": csrf_token,
        }

    @app.before_request
    def protect_from_csrf():
        if request.method == "POST" and not valid_csrf_token(
            request.form.get("csrf_token", "")
        ):
            abort(400, description="Missing or invalid CSRF token.")

    register_routes(app)
    return app


def csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def valid_csrf_token(token):
    expected = session.get("_csrf_token")
    return bool(expected and token and hmac.compare_digest(expected, token))


def normalize_phone(phone):
    phone = phone.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    return phone


def get_db():
    if "db" not in g:
        worker_env = request.environ.get("workers.env") if has_request_context() else None
        if worker_env is not None:
            from cloudflare_d1 import D1Database

            g.db = D1Database(worker_env.DB)
        else:
            g.db = sqlite3.connect(current_app_config_database())
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def current_app_config_database():
    from flask import current_app

    return current_app.config["DATABASE"]


def init_db(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            phone TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            description TEXT NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0,
            price_on_request INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            total REAL NOT NULL,
            status TEXT NOT NULL,
            customer_name TEXT NOT NULL,
            delivery_address TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            product_id INTEGER NOT NULL REFERENCES products(id),
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY,
            user_id INTEGER REFERENCES users(id),
            product_id INTEGER NOT NULL REFERENCES products(id),
            rating INTEGER NOT NULL,
            review_text TEXT NOT NULL,
            sentiment TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS support_messages (
            id INTEGER PRIMARY KEY,
            user_id INTEGER REFERENCES users(id),
            session_id TEXT NOT NULL,
            message TEXT NOT NULL,
            response TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sales_history (
            month TEXT PRIMARY KEY,
            revenue REAL NOT NULL
        );
        """
    )
    migrate_currency_to_inr(connection)
    migrate_catalog_to_jewellery(connection)
    for product in PRODUCTS:
        connection.execute(
            """INSERT INTO products
               (name, category, price, description, stock, price_on_request, is_active)
               SELECT ?, ?, 0, ?, 0, 1, 1
               WHERE NOT EXISTS (SELECT 1 FROM products WHERE name = ?)""",
            (product[0], product[1], product[2], product[0]),
        )
    connection.executemany(
        "INSERT OR IGNORE INTO sales_history (month, revenue) VALUES (?, ?)",
        SALES_HISTORY,
    )
    connection.commit()
    connection.close()


def migrate_currency_to_inr(connection):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version >= CURRENCY_MIGRATION_VERSION:
        return

    placeholders = ", ".join("?" for _price in USD_SAMPLE_PRICES)
    connection.execute(
        f"""UPDATE products SET price = ROUND(price * ?, 2)
            WHERE price IN ({placeholders})""",
        (USD_TO_INR_RATE, *USD_SAMPLE_PRICES),
    )
    connection.execute(
        "UPDATE order_items SET unit_price = ROUND(unit_price * ?, 2)",
        (USD_TO_INR_RATE,),
    )
    connection.execute(
        "UPDATE orders SET total = ROUND(total * ?, 2)",
        (USD_TO_INR_RATE,),
    )
    connection.execute(
        "UPDATE sales_history SET revenue = ROUND(revenue * ?, 2)",
        (USD_TO_INR_RATE,),
    )
    connection.execute(f"PRAGMA user_version = {CURRENCY_MIGRATION_VERSION}")


def migrate_catalog_to_jewellery(connection):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version >= CATALOG_MIGRATION_VERSION:
        return

    columns = {
        row[1] for row in connection.execute("PRAGMA table_info(products)")
    }
    if "price_on_request" not in columns:
        connection.execute(
            "ALTER TABLE products ADD COLUMN price_on_request INTEGER NOT NULL DEFAULT 0"
        )
    if "is_active" not in columns:
        connection.execute(
            "ALTER TABLE products ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1"
        )
    placeholders = ", ".join("?" for _name in LEGACY_SAMPLE_PRODUCT_NAMES)
    connection.execute(
        f"UPDATE products SET is_active = 0 WHERE name IN ({placeholders})",
        LEGACY_SAMPLE_PRODUCT_NAMES,
    )
    connection.execute(f"PRAGMA user_version = {CATALOG_MIGRATION_VERSION}")


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return get_db().execute(
        "SELECT id, phone FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not get_current_user():
            flash("Log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def index():
    query = request.args.get("q", "").strip()
    products = search_products(query) if query else get_products()
    recommendations = recommend_products(
        get_current_user()["id"] if get_current_user() else None, limit=4
    )
    return render_template(
        "index.html",
        products=products,
        recommendations=recommendations,
        query=query,
    )

def search():
    query = request.args.get("q", "").strip()
    return redirect(url_for("index", q=query))

def product_detail(product_id):
    product = get_product(product_id)
    if product is None:
        abort(404)
    reviews = get_db().execute(
        """SELECT reviews.*, users.phone FROM reviews
           LEFT JOIN users ON users.id = reviews.user_id
           WHERE product_id = ? ORDER BY reviews.id DESC""",
        (product_id,),
    ).fetchall()
    related = recommend_products(
        get_current_user()["id"] if get_current_user() else None,
        limit=4,
        exclude_ids={product_id},
        category=product["category"],
    )
    return render_template(
        "product.html", product=product, reviews=reviews, related=related
    )

def add_to_cart(product_id):
    product = get_product(product_id)
    if product is None:
        abort(404)
    if product["price_on_request"]:
        flash("This item is available by inquiry and cannot be purchased through demo checkout.", "error")
        return redirect(url_for("product_detail", product_id=product_id))
    try:
        quantity = int(request.form.get("quantity", 1))
    except ValueError:
        quantity = 0
    cart = session.get("cart", {})
    current_quantity = int(cart.get(str(product_id), 0))
    if quantity < 1 or current_quantity + quantity > product["stock"]:
        flash("Choose a valid quantity that is available in stock.", "error")
    else:
        cart[str(product_id)] = current_quantity + quantity
        session["cart"] = cart
        flash(f"{product['name']} added to your cart.", "success")
    return redirect(url_for("product_detail", product_id=product_id))

def cart():
    return render_template("cart.html", items=get_cart_items())

def update_cart():
    cart = {}
    invalid_quantity = False
    for key, value in request.form.items():
        if not key.startswith("quantity_"):
            continue
        try:
            product_id = int(key.removeprefix("quantity_"))
            quantity = int(value)
        except ValueError:
            invalid_quantity = True
            continue
        product = get_product(product_id)
        if quantity == 0:
            continue
        if product and not product["price_on_request"] and 0 < quantity <= product["stock"]:
            cart[str(product_id)] = quantity
        else:
            invalid_quantity = True
    session["cart"] = cart
    if invalid_quantity:
        flash("Some cart quantities were invalid or unavailable; those items were removed.", "error")
    else:
        flash("Your cart has been updated.", "success")
    return redirect(url_for("cart"))

def remove_from_cart(product_id):
    cart = session.get("cart", {})
    cart.pop(str(product_id), None)
    session["cart"] = cart
    flash("Item removed from your cart.", "success")
    return redirect(url_for("cart"))

@login_required
def checkout():
    items = get_cart_items()
    if not items:
        flash("Add an item to your cart before checking out.", "error")
        return redirect(url_for("cart"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        address = request.form.get("address", "").strip()
        if not name or len(name) > 100 or not address or len(address) > 300:
            flash("Enter a valid name and delivery address.", "error")
            return render_template("checkout.html", items=items)
        db = get_db()
        try:
            total = sum(item["product"]["price"] * item["quantity"] for item in items)
            if hasattr(db, "place_order"):
                order_id = db.place_order(
                    get_current_user()["id"],
                    total,
                    name,
                    address,
                    datetime.now().strftime("%Y-%m-%d %H:%M"),
                    items,
                )
            else:
                with db:
                    order_cursor = db.execute(
                        """INSERT INTO orders (user_id, total, status, customer_name,
                           delivery_address, created_at) VALUES (?, ?, 'Confirmed', ?, ?, ?)""",
                        (
                            get_current_user()["id"],
                            total,
                            name,
                            address,
                            datetime.now().strftime("%Y-%m-%d %H:%M"),
                        ),
                    )
                    order_id = order_cursor.lastrowid
                    for item in items:
                        product = item["product"]
                        changed = db.execute(
                            "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                            (item["quantity"], product["id"], item["quantity"]),
                        ).rowcount
                        if not changed:
                            raise ValueError("An item is no longer available in that quantity.")
                        db.execute(
                            """INSERT INTO order_items
                               (order_id, product_id, quantity, unit_price)
                               VALUES (?, ?, ?, ?)""",
                            (order_id, product["id"], item["quantity"], product["price"]),
                        )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("cart"))
        session["cart"] = {}
        flash("Demo order placed. No payment was collected.", "success")
        return redirect(url_for("order_detail", order_id=order_id))
    return render_template("checkout.html", items=items)

@login_required
def orders():
    rows = get_db().execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC",
        (get_current_user()["id"],),
    ).fetchall()
    return render_template("orders.html", orders=rows)

@login_required
def order_detail(order_id):
    order = get_db().execute(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id, get_current_user()["id"]),
    ).fetchone()
    if order is None:
        abort(404)
    items = get_db().execute(
        """SELECT order_items.*, products.name FROM order_items
           JOIN products ON products.id = order_items.product_id
           WHERE order_id = ?""",
        (order_id,),
    ).fetchall()
    return render_template("order_detail.html", order=order, items=items)

def register():
    if request.method == "POST":
        phone = normalize_phone(request.form.get("phone", ""))
        password = request.form.get("password", "")
        if not re.fullmatch(r"\+?\d{10,15}", phone, flags=re.ASCII):
            flash("Enter a valid phone number, including country code if needed.", "error")
        elif len(password) < 8 or len(password) > 128:
            flash("Password must contain between 8 and 128 characters.", "error")
        else:
            try:
                cursor = get_db().execute(
                    "INSERT INTO users (phone, password_hash) VALUES (?, ?)",
                    (phone, generate_password_hash(password)),
                )
                get_db().commit()
                cart = session.get("cart", {})
                session.clear()
                if cart:
                    session["cart"] = cart
                session["user_id"] = cursor.lastrowid
                return redirect(url_for("index"))
            except (sqlite3.IntegrityError, DatabaseIntegrityError):
                flash("That phone number already has an account. Please log in.", "error")
    return render_template("register.html")

def login():
    if request.method == "POST":
        phone = normalize_phone(request.form.get("phone", ""))
        user = get_db().execute(
            "SELECT * FROM users WHERE phone = ?", (phone,)
        ).fetchone()
        password = request.form.get("password", "")
        if (
            user
            and len(password) <= 128
            and check_password_hash(user["password_hash"], password)
        ):
            cart = session.get("cart", {})
            session.clear()
            if cart:
                session["cart"] = cart
            session["user_id"] = user["id"]
            return redirect(url_for("index"))
        flash("Phone number or password was not recognized.", "error")
    return render_template("login.html")

def logout():
    session.clear()
    flash("You are logged out.", "success")
    return redirect(url_for("index"))

@login_required
def add_review(product_id):
    product = get_product(product_id)
    if product is None:
        abort(404)
    text = request.form.get("review", "").strip()
    try:
        rating = int(request.form.get("rating", 0))
    except ValueError:
        rating = 0
    if not text or len(text) > 1000 or rating not in range(1, 6):
        flash("Add a review under 1,000 characters and choose a 1-5 star rating.", "error")
    else:
        sentiment = classify_sentiment(text)
        get_db().execute(
            """INSERT INTO reviews (user_id, product_id, rating, review_text, sentiment)
               VALUES (?, ?, ?, ?, ?)""",
            (get_current_user()["id"], product_id, rating, text, sentiment),
        )
        get_db().commit()
        flash(f"Review saved. The local model classified it as {sentiment}.", "success")
    return redirect(url_for("product_detail", product_id=product_id))

def support():
    message = ""
    if request.method == "POST":
        message = request.form.get("message", "").strip()
        if not message or len(message) > 1000:
            flash("Enter a support message under 1,000 characters.", "error")
        else:
            response = answer_support_question(message)
            user = get_current_user()
            session.setdefault("_support_id", os.urandom(12).hex())
            get_db().execute(
                """INSERT INTO support_messages (user_id, session_id, message,
                   response, created_at) VALUES (?, ?, ?, ?, ?)""",
                (
                    user["id"] if user else None,
                    session.get("_support_id", ""),
                    message,
                    response,
                    datetime.now().strftime("%Y-%m-%d %H:%M"),
                ),
            )
            get_db().commit()
    session.setdefault("_support_id", os.urandom(12).hex())
    conversation = get_db().execute(
        """SELECT message, response, created_at FROM support_messages
           WHERE session_id = ? ORDER BY id DESC LIMIT 10""",
        (session["_support_id"],),
    ).fetchall()
    return render_template(
        "support.html",
        conversation=list(reversed(conversation)),
        message=message,
    )

@login_required
def insights():
    history = get_db().execute(
        "SELECT month, revenue FROM sales_history ORDER BY month"
    ).fetchall()
    forecast = forecast_sales([row["revenue"] for row in history])
    sentiment_counts = get_db().execute(
        "SELECT sentiment, COUNT(*) AS count FROM reviews GROUP BY sentiment"
    ).fetchall()
    return render_template(
        "insights.html",
        history=history,
        forecast=forecast,
        sentiment_counts={row["sentiment"]: row["count"] for row in sentiment_counts},
    )

def register_routes(app):
    routes = (
        ("/", "index", index, ("GET",)),
        ("/search", "search", search, ("GET",)),
        ("/product/<int:product_id>", "product_detail", product_detail, ("GET",)),
        ("/cart/add/<int:product_id>", "add_to_cart", add_to_cart, ("POST",)),
        ("/cart", "cart", cart, ("GET",)),
        ("/cart/update", "update_cart", update_cart, ("POST",)),
        ("/cart/remove/<int:product_id>", "remove_from_cart", remove_from_cart, ("POST",)),
        ("/checkout", "checkout", checkout, ("GET", "POST")),
        ("/orders", "orders", orders, ("GET",)),
        ("/orders/<int:order_id>", "order_detail", order_detail, ("GET",)),
        ("/register", "register", register, ("GET", "POST")),
        ("/login", "login", login, ("GET", "POST")),
        ("/logout", "logout", logout, ("POST",)),
        ("/product/<int:product_id>/review", "add_review", add_review, ("POST",)),
        ("/support", "support", support, ("GET", "POST")),
        ("/insights", "insights", insights, ("GET",)),
    )
    for rule, endpoint, view, methods in routes:
        app.add_url_rule(rule, endpoint, view, methods=methods)


def get_product(product_id):
    return get_db().execute(
        "SELECT * FROM products WHERE id = ? AND is_active = 1", (product_id,)
    ).fetchone()


def get_products():
    return get_db().execute(
        "SELECT * FROM products WHERE is_active = 1 ORDER BY id"
    ).fetchall()


def search_products(query):
    products = get_products()
    if not query:
        return products
    documents = [
        tokenize(f"{product['name']} {product['category']} {product['description']}")
        for product in products
    ]
    document_frequency = Counter(
        term for document in documents for term in set(document)
    )
    query_terms = set(tokenize(query))
    for term in tuple(query_terms):
        query_terms.update(SYNONYMS.get(term, []))
    document_count = len(documents)

    def vectorize(words):
        counts = Counter(words)
        return {
            term: (1 + math.log(count))
            * (math.log((document_count + 1) / (document_frequency[term] + 1)) + 1)
            for term, count in counts.items()
        }

    query_vector = vectorize([term for term in query_terms if term in document_frequency])
    if not query_vector:
        return []
    query_norm = math.sqrt(sum(weight * weight for weight in query_vector.values()))
    ranked = []
    for product, words in zip(products, documents):
        product_vector = vectorize(words)
        product_norm = math.sqrt(sum(weight * weight for weight in product_vector.values()))
        if not product_norm:
            continue
        score = sum(
            weight * product_vector.get(term, 0)
            for term, weight in query_vector.items()
        ) / (query_norm * product_norm)
        if score > 0:
            ranked.append((score, product))
    return [product for _score, product in sorted(ranked, key=lambda item: item[0], reverse=True)]


def recommend_products(user_id=None, limit=6, exclude_ids=None, category=None):
    excluded = set(exclude_ids or ())
    db = get_db()
    affinity = Counter()
    if user_id:
        purchases = db.execute(
            """SELECT products.category, order_items.product_id, order_items.quantity
               FROM orders JOIN order_items ON orders.id = order_items.order_id
               JOIN products ON products.id = order_items.product_id
               WHERE orders.user_id = ?""",
            (user_id,),
        ).fetchall()
        for purchase in purchases:
            affinity[purchase["category"]] += purchase["quantity"]
    if category:
        affinity[category] += 2
    popularity = Counter()
    rows = db.execute(
        """SELECT order_items.product_id, SUM(order_items.quantity) AS quantity
           FROM order_items GROUP BY order_items.product_id"""
    ).fetchall()
    popularity.update({row["product_id"]: row["quantity"] for row in rows})
    products = get_products()
    if not products:
        return []
    max_popularity = max(popularity.values(), default=0) or 1
    scored = []
    for product in products:
        if (
            product["id"] in excluded
            or (product["stock"] < 1 and not product["price_on_request"])
        ):
            continue
        score = 0.15 * popularity[product["id"]] / max_popularity
        if affinity:
            score += 0.7 * affinity[product["category"]] / max(affinity.values())
        else:
            score += 0.2
        scored.append((score, product["id"], product))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:limit]]


def get_cart_items():
    cart = session.get("cart", {})
    items = []
    for product_id, quantity in cart.items():
        try:
            product = get_product(int(product_id))
            quantity = int(quantity)
        except (ValueError, TypeError):
            continue
        if product and not product["price_on_request"] and quantity > 0:
            items.append(
                {
                    "product": product,
                    "quantity": min(quantity, product["stock"]),
                    "subtotal": product["price"] * min(quantity, product["stock"]),
                }
            )
    return [item for item in items if item["quantity"]]


def forecast_sales(values, periods=3):
    if not values:
        return []
    count = len(values)
    x_mean = (count - 1) / 2
    y_mean = sum(values) / count
    denominator = sum((index - x_mean) ** 2 for index in range(count))
    slope = (
        sum((index - x_mean) * (value - y_mean) for index, value in enumerate(values))
        / denominator
        if denominator
        else 0
    )
    predictions = []
    for step in range(periods):
        prediction = max(0, y_mean + slope * (count + step - x_mean))
        predictions.append(round(prediction, 2))
    return predictions


def answer_support_question(message):
    intent = classify_support_intent(message)
    if intent == "greeting":
        return "Hi! I can help find products, check your latest order, and answer questions about checkout or returns."
    if intent == "order":
        user = get_current_user()
        if user:
            order = get_db().execute(
                "SELECT id, status, created_at FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                (user["id"],),
            ).fetchone()
            if order:
                return (
                    f"Your latest order #{order['id']} is {order['status']} "
                    f"(placed {order['created_at']}). View it in Order history."
                )
        return "Sign in and open Order history to see your order status. Demo orders are confirmed immediately."
    if intent == "returns":
        return "For this demo, returns are not processed automatically. Please leave your order number and request; this is saved in the demo support inbox."
    if intent == "checkout":
        return "Checkout is a demonstration only. It records an order but does not collect payment or card details."
    matches = search_products(message)[:3]
    if matches:
        names = ", ".join(product["name"] for product in matches)
        return f"These catalog items may help: {names}. Use search or open a product page for details."
    return "I couldn't find a catalog answer for that. Leave your question here and it will be saved in the demo support inbox."


if __name__ == "__main__":
    create_app().run(debug=os.environ.get("FLASK_DEBUG") == "1")
