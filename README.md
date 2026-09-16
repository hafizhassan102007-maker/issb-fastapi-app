# ISSB FastAPI App

Junoon E Sarhad is a FastAPI and MongoDB application for ISSB preparation. It provides candidate accounts, readiness analysis, quizzes, preparation plans, leaderboard pages, manual payment review, premium content, and an admin console.

## Local setup

Create a virtual environment and install the pinned dependencies:

```bash
python -m venv .venv
. .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run the application:

```bash
./run.sh
# Windows PowerShell:
./run.ps1
```

Open `http://localhost:8000`.

## Required environment variables

Create `.env` locally, but never commit it or copy it into a Docker image. Render should receive these values through its Environment settings.

```dotenv
SECRET_KEY=<random value of at least 32 characters>
MONGODB_URI=mongodb+srv://<least-privilege-user>:<password>@<cluster>/?retryWrites=true&w=majority
MONGODB_DATABASE=issb
ADMIN_EMAIL=admin@example.com
PUBLIC_BASE_URL=https://your-public-domain.example
```

Optional integrations:

```dotenv
GEMINI_API_KEY=<Gemini API key>
JAZZCASH_MERCHANT_ID=<merchant id>
JAZZCASH_PASSWORD=<merchant password>
JAZZCASH_INTEGRITY_SALT=<integrity salt>
JAZZCASH_RETURN_URL=https://your-public-domain.example/payment
```

`SECRET_KEY`, `MONGODB_URI`, Gemini credentials, payment credentials, and admin credentials are secrets. Rotate them immediately if they appear in logs, screenshots, source control, or public messages.

## Authentication and admin authorization

- Passwords are hashed with Argon2 and are never stored as plain text.
- Login creates a JWT in an `HttpOnly`, `Secure`, `SameSite=Lax` cookie with a two-hour expiry.
- `SECRET_KEY` is mandatory. The app refuses to start if it is missing or shorter than 32 characters.
- Admin access does **not** use an `ADMIN_KEY` environment variable. The old query-string and hidden-form key mechanism was retired because URLs and form fields can leak secrets.
- Every admin page and admin API checks the logged-in user against the configured `ADMIN_EMAIL`.
- Admin authorization must be tested for both an unauthenticated user and a normal authenticated user. A normal user must never be able to list users, change premium access, edit quiz questions, approve payments, or delete records.

## Quiz access and randomization

- Normal users can start up to 3 quizzes in any rolling 7-day period.
- Normal users can start up to 10 quizzes in total.
- Premium users are not subject to either quiz limit.
- Each quiz selects up to 5 questions randomly from the chosen category when it starts.
- The selected question order is stored with the attempt, so questions do not change while the user navigates between pages.
- A quiz start counts toward the limit even if the attempt is abandoned. This prevents the limit being bypassed by repeatedly opening new attempts.
- Answer, navigation, and submission endpoints verify that the logged-in user owns the quiz attempt.

## Request security middleware

The application middleware runs for every request. For `POST`, `PUT`, `PATCH`, and `DELETE`, it checks the `Origin` header, or the `Referer` header when `Origin` is absent, and blocks a clearly cross-site request with HTTP 403. This reduces cookie-based cross-site form attacks.

It also adds:

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy` disabling camera, microphone, and geolocation
- `Content-Security-Policy: frame-ancestors 'none'`
- HTTPS `Strict-Transport-Security`

This middleware is helpful defense in depth, but it is not a complete security system. The project still needs production rate limiting, monitoring, dependency updates, and a dedicated CSRF token if cross-site compatibility or proxy behavior makes header checks unreliable.

## Database security

MongoDB is accessed only by the backend through `MONGODB_URI`; browser code does not connect directly to MongoDB.

In MongoDB Atlas:

1. Create a dedicated application database user with only the permissions needed for the `issb` database.
2. Do not use an Atlas owner account in `MONGODB_URI`.
3. Restrict Network Access to Render's approved outbound addresses or a private network. Do not leave `0.0.0.0/0` enabled.
4. Enable TLS, alerts, and backups according to the Atlas plan.
5. Rotate the database password if the URI was exposed.

## Uploaded payment receipts

Receipts are currently written to `Static/payment_receipts`. Local disk on many hosts, including ephemeral deployments, is not durable storage. Before relying on this in production, move receipts to private object storage and serve them through an authenticated download endpoint. Do not expose payment receipts as public static files.

Uploaded files are limited to 5 MB and checked against basic file signatures before being saved. This is validation, not a replacement for private storage or malware scanning.

## Docker and deployment

`.dockerignore` excludes `.env`, `.venv`, Python caches, and receipt directories. Set secrets in the hosting provider instead of copying them into the image.

After deploying, verify:

```text
GET /robots.txt        -> 200
GET /sitemap.xml       -> 200 and public URLs only
GET /admin             -> login redirect when unauthenticated
GET /api/admin/users   -> 403 when unauthenticated or logged in as a normal user
```

The public sitemap should not contain `/admin`, `/api/`, `/login`, `/profile`, or `/payment`.

## SEO endpoints

- `/robots.txt` allows public crawling and disallows private/admin/API routes.
- `/sitemap.xml` lists only public pages.
- Public HTML pages include a description, canonical URL, and Open Graph metadata.

## Data backup versus access protection

MongoDB Atlas persistence protects data from normal application restarts, but it is not the same as access control or backup. Use Atlas backups and test restoration separately. Access protection depends on strong credentials, limited database permissions, restricted network access, and correct application authorization.
