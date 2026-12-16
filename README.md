# ANIRESH Shop — Ecommerce + AI/ML Demo

A locally runnable Flask storefront with product discovery, a SQLite-backed cart and demo checkout, mobile-number accounts, order history, reviews, and small AI/ML features.

## Features

- Product catalog with related-term search using TF-IDF cosine similarity and a small synonym map.
- Content/category and purchase-history recommendations, with popular products for visitors.
- Mobile-number registration and login with salted password hashing.
- Session cart, stock checks, demo checkout, and account-scoped purchase history.
- Local AI/ML shopping chatbot using a Naive Bayes intent classifier for support questions and TF-IDF retrieval for catalog recommendations. Recent chat history is stored locally per browser session.
- Product reviews classified as positive, neutral, or negative by a Multinomial Naive Bayes model trained on a small example corpus.
- Sales trend forecast using least-squares linear regression over generated sample data.

## Run locally

Requires Python 3.10 or later.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. The SQLite database is created automatically under `instance/`.

To use `python` instead of the Windows `py` launcher, substitute `python -m venv .venv` for the first command. Set a private `SECRET_KEY`, `COOKIE_SECURE=1`, and `DATABASE_PATH` environment variable before deploying beyond local development. Do not enable Flask debug mode on a public server.

## Test

```powershell
python -m unittest discover -s tests -v
```

## Demo limits and production work

The catalog and sales history are sample data. Checkout records an order and adjusts inventory, but does **not** process a payment. Mobile numbers are account identifiers; no SMS verification or messages are sent. The chatbot runs locally without a hosted model or API key and is not staffed customer support. Its intent model is trained on a small example corpus; the models are deliberately small and transparent, and are not a substitute for models trained on representative business data.

Before production use, add CSRF protection, rate limiting, phone verification through an SMS provider, a real payment provider and webhook verification, privacy/retention controls, a production database, monitoring, and security review. Configure HTTPS and a strong secret key.
