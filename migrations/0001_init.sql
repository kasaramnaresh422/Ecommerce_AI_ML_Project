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
    stock INTEGER NOT NULL DEFAULT 0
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

INSERT OR IGNORE INTO products (name, category, price, description, stock) VALUES
    ('AeroTune Wireless Headphones', 'Audio', 79.99, 'Bluetooth headphones with active noise cancellation and a 30-hour battery.', 24),
    ('PulseFit Smart Watch', 'Wearables', 129.00, 'Water-resistant fitness watch with heart-rate tracking, GPS, and sleep insights.', 18),
    ('Nova Phone 128GB', 'Electronics', 549.00, 'Unlocked smartphone with an OLED display, fast charging, and a sharp camera.', 12),
    ('Everyday Laptop 14', 'Computers', 899.00, 'Lightweight laptop for work and study with 16GB memory and all-day battery life.', 9),
    ('Trailblazer Backpack', 'Travel', 64.50, 'Comfortable 28L travel backpack with a padded laptop sleeve and water-resistant fabric.', 30),
    ('HydraSteel Bottle', 'Lifestyle', 28.00, 'Insulated stainless-steel water bottle that keeps drinks cold during workouts and hikes.', 42),
    ('Luma Desk Lamp', 'Home', 42.00, 'Adjustable LED desk lamp with warm lighting, brightness control, and USB charging.', 20),
    ('BrewMate Coffee Maker', 'Home', 89.95, 'Programmable drip coffee maker with a reusable filter and thermal carafe.', 14),
    ('Focus Mechanical Keyboard', 'Computers', 74.00, 'Quiet mechanical keyboard with a compact layout, tactile keys, and USB-C.', 16),
    ('SoundPod Mini Speaker', 'Audio', 45.00, 'Portable Bluetooth speaker with rich sound, a waterproof shell, and 12-hour playtime.', 25),
    ('MoveWell Yoga Mat', 'Fitness', 35.00, 'Non-slip cushioned exercise mat for yoga, stretching, and home workouts.', 35),
    ('SnapShot Digital Camera', 'Electronics', 329.00, 'Compact digital camera with image stabilization, a bright lens, and 4K video.', 8);

INSERT OR IGNORE INTO sales_history (month, revenue) VALUES
    ('2025-01', 18400),
    ('2025-02', 19100),
    ('2025-03', 20500),
    ('2025-04', 19900),
    ('2025-05', 21800),
    ('2025-06', 22400),
    ('2025-07', 23200),
    ('2025-08', 22900),
    ('2025-09', 24700),
    ('2025-10', 26100),
    ('2025-11', 27900),
    ('2025-12', 29600);

INSERT OR IGNORE INTO reviews
    (id, user_id, product_id, rating, review_text, sentiment)
VALUES
    (1, NULL, 1, 5, 'Fantastic sound and comfortable fit.', 'positive'),
    (2, NULL, 1, 4, 'Great battery life and easy to use.', 'positive'),
    (3, NULL, 4, 3, 'The laptop works as expected.', 'neutral'),
    (4, NULL, 3, 2, 'Disappointing battery life and poor value.', 'negative');
