# ANIRESH Shop — Ecommerce + AI/ML Demo

A locally runnable Flask jewellery catalogue with product discovery, mobile-number accounts, order history, reviews, and small AI/ML features.

## Features

- Jewellery catalogue inspired by publicly listed product names and reference codes from [Lalithaa Jewellery](https://www.lalithaajewellery.com/).
- Product discovery with related-term search using TF-IDF cosine similarity and a small synonym map.
- Content/category and purchase-history recommendations, with popular products for visitors.
- Mobile-number registration and login with salted password hashing.
- Inquiry-only product listings. Prices and availability must be confirmed with the retailer; these products cannot be added to the demo cart or checked out.
- Account-scoped purchase history that preserves legacy order records.
- Local AI/ML shopping chatbot using a Naive Bayes intent classifier for support questions and TF-IDF retrieval for catalog recommendations. Recent chat history is available per browser session.
- Product reviews classified as positive, neutral, or negative by a Multinomial Naive Bayes model trained on a small example corpus.
- Sales trend forecast using least-squares linear regression over generated sample data.

Legacy demo amounts and sample revenue are shown in Indian rupees (INR). Existing
dollar amounts were converted at USD 1 = INR 92.10 ([reference rate dated
2026-12-16](https://api.frankfurter.dev/v1/2026-12-16?base=USD&symbols=INR)).
These converted values are not prices for the jewellery catalogue.

## Run locally

Requires Python 3.10 or later.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
python app.py
```

Open <http://127.0.0.1:5000>. The SQLite database is created automatically under `instance/`.

To use `python` instead of the Windows `py` launcher, substitute `python -m venv .venv` for the first command. Set a private `SECRET_KEY`, `COOKIE_SECURE=1`, and `DATABASE_PATH` environment variable before deploying beyond local development. Do not enable Flask debug mode on a public server.

## Deploy to Cloudflare Workers

The Cloudflare deployment runs Flask on Python Workers and stores application data in Cloudflare D1. It requires a Cloudflare account, Node.js, and `uv`.

1. Install the Python Worker dependencies and prepare static and template assets:

   ```powershell
   uv sync
   uv run python prepare_cloudflare_assets.py
   ```

2. Authenticate with Cloudflare and create the D1 database:

   ```powershell
   uv run pywrangler login
   uv run pywrangler d1 create ecommerce-ai-ml-project
   ```

   Copy the returned database ID into `wrangler.jsonc` as `database_id`.

3. Apply the schema and sample catalog data, set a private session secret, and deploy:

   ```powershell
   uv run pywrangler d1 migrations apply ecommerce-ai-ml-project --remote
   uv run pywrangler secret put SECRET_KEY
   uv run pywrangler deploy
   ```

   Generate a unique secret of at least 32 random bytes when prompted. Keep it private and reuse it for later deployments so existing sessions remain valid. The local `instance/ecommerce.sqlite` database is not uploaded; D1 starts with the sample catalog and sales history in the migration.

For local Worker testing, run `uv run pywrangler dev` after preparing the assets. The configured D1 migrations are applied to Wrangler's local D1 database.

## Test

```powershell
python -m unittest discover -s tests -v
```

## Demo limits and production work

The jewellery catalogue is a demonstration selection based on publicly visible retailer product names and reference codes; no product images or fixed prices are included. Confirm products, prices, and availability with the retailer. Sales history is sample data. Any remaining demo checkout records an order and adjusts inventory, but does **not** process a payment. Mobile numbers are account identifiers; no SMS verification or messages are sent. The chatbot runs locally without a hosted model or API key and is not staffed customer support. Its intent model is trained on a small example corpus; the models are deliberately small and transparent, and are not a substitute for models trained on representative business data.

Before production use, add CSRF protection, rate limiting, phone verification through an SMS provider, a real payment provider and webhook verification, privacy/retention controls, a production database, monitoring, and security review. Configure HTTPS and a strong secret key.
