# Visual Ingredient-to-Recipe Assistant

A cooking assistant foundation that turns ingredient photos into reviewed ingredients and recipe recommendations. Phase 3 adds secure image recognition and confirmation; Phase 4 adds local dataset ingestion, deterministic ingredient matching, dietary filters, recipe ranking, and optional semantic search. LLM-based recipe generation is not part of these phases.

## Technology stack

- Frontend: React, TypeScript, Vite, Tailwind CSS, React Router, Axios, TanStack Query, Zustand
- Backend: Python 3.12, FastAPI, Pydantic Settings, SQLAlchemy 2, Alembic, psycopg 3
- Infrastructure: PostgreSQL 16 with pgvector, Redis 7, Docker Compose, Adminer
- Vision: Pillow, OpenCV, Ultralytics YOLO, Gemini and OpenAI provider adapters
- Retrieval: sentence-transformers and pgvector cosine search (optional model download)

## Database architecture

Seventeen SQLAlchemy tables cover users and preferences, ingredient masters and aliases, user inventory and detections, uploaded images, recipes and recipe ingredients/steps/embeddings, unresolved recipe ingredients, ingestion runs, substitutions, chat sessions/messages, and favorites. UUIDs identify users, recipes, sessions, messages, detections, uploads, and ingestion runs; ingredient master rows use integer IDs. User password values are represented only by `password_hash`. Uploaded image contents are not stored in PostgreSQL; detections hold a private storage key.

Recipe vectors use `vector(384)` and an HNSW cosine-distance index. Phase 4 generates real vectors with the configured Sentence Transformers model; it never inserts synthetic values. The Phase 2 seed script still does not create embeddings. Flexible preference and model metadata use PostgreSQL JSONB. Relationships and delete behavior are declared in the model layer under `backend/app/models/`.

## Start and stop infrastructure

Copy the root environment template once and set a non-default local password before using this for anything beyond local development:

```bash
cp .env.example .env
# edit .env and set POSTGRES_PASSWORD

docker compose up -d
docker compose ps
```

This starts PostgreSQL at `localhost:5432`, Redis at `localhost:6379`, and Adminer at <http://localhost:8080>. Adminer server name is `postgres`; use the configured PostgreSQL user, password, and database `recipe_db`.

Stop containers while retaining data:

```bash
docker compose stop
docker compose start
```

Or remove the containers and network while preserving named volumes:

```bash
docker compose down
```

Do not add `-v` to the down command unless you intentionally want to delete persisted local data.

## Backend setup

Use Python 3.12. From the repository root:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
```

Set `DATABASE_URL` in `backend/.env` to match the root `POSTGRES_PASSWORD`, for example:

```text
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/recipe_db
REDIS_URL=redis://localhost:6379/0
```

Apply migrations and seed the starter ingredients and recipes:

```bash
alembic upgrade head
python -m app.database.seed
```

Run the API:

```bash
uvicorn app.main:app --reload --port 8000
```

The app does not connect to PostgreSQL or Redis as part of startup. The health endpoint reports each service independently. Alembic owns schema changes; application startup never calls `Base.metadata.create_all`.

### Phase 3 image recognition

Images are validated from their actual contents, EXIF-corrected, converted to RGB, resized to at most 1536 pixels, and re-encoded as JPEG. Development storage is private under `backend/uploads`; API responses expose a UUID filename, never a local path. Uploaded image records and confirmation fields are added by the additive Alembic revision `b010c2967347`; run `alembic upgrade head` after upgrading the code.

The hybrid route uses an ingredient-specific YOLO model when configured and sufficiently confident. It asks the configured VLM to resolve empty/uncertain detections or when YOLO weights are unavailable. It does not average confidence scores or assume predictions represent the same object. **No ingredient-specific weights are included**: YOLO reports unavailable until you train and configure suitable weights. The provided dataset config lists 29 classes and its README explains how to collect, annotate, split, train, and evaluate data. It includes no fabricated labels, weights, or accuracy claims.

Select `AI_PROVIDER=gemini`, `openai`, or `none`; set the corresponding backend-only API key and model in `backend/.env`. `none` disables VLM use. Gemini and OpenAI provider calls use structured outputs, schema validation, request timeouts, and one bounded retry for transient errors. Tests mock provider responses, so they do not make paid calls. Provider confidence is stored as model-reported metadata, not a calibrated probability.

The API flow is `POST /api/images/upload`, then `POST /api/ingredients/detect/hybrid` (or `/vlm` or `/yolo`) with the returned `image_id`, review via `GET /api/ingredients/detections/{detection_id}`, then `POST /api/ingredients/confirm` with database ingredient IDs. `GET /api/ingredients` supplies canonical choices. Unknown names remain visible for review; only canonical ingredient IDs can be confirmed. Predictions are stored in `ingredient_detections`; they do not enter `user_ingredients` unless the user explicitly confirms them. This phase has no authentication UI, so anonymous confirmations update the detection record only. Supplying an existing `user_id` writes the confirmed subset to inventory. A retention cleanup function is available at `app.services.image_retention.remove_expired_uploads`; schedule it with your deployment's job runner to enforce `IMAGE_RETENTION_DAYS`.

Upload protection includes a 10 MB byte limit, 40 MP dimension ceiling, UUID-only private storage keys, per-IP upload throttling (Redis-backed with process-local fallback), and no arbitrary URL fetching or public static mount. Configure `UPLOAD_DIR`, `MAX_IMAGE_SIZE_MB`, `IMAGE_RETENTION_DAYS`, `UPLOAD_RATE_LIMIT_PER_MINUTE`, `VISION_REQUEST_TIMEOUT_SECONDS`, `YOLO_MODEL_PATH`, `YOLO_DATA_CONFIG`, `YOLO_CONFIDENCE_THRESHOLD`, and `YOLO_IOU_THRESHOLD` in `backend/.env`.

## Migrations

Create a migration after changing models and review the generated file before applying it:

```bash
cd backend
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
alembic current
```

To downgrade one revision when it is safe to do so:

```bash
alembic downgrade -1
```

The initial migration enables the pgvector extension before it creates vector columns. It does not remove the extension during downgrade because other database objects may use it.

## Redis

Redis uses append-only persistence in the `redis_data` volume. The shared async client is created lazily, supports get/set/delete and ping checks, and is closed during application shutdown. Redis is optional for starting the API.

## API endpoints

- `GET /` — Phase 1 root response
- `GET /api/health` — PostgreSQL, pgvector, and Redis connectivity status
- `GET /api/ingredients?skip=0&limit=100` — paginated ingredient master list
- `GET /api/ingredients/{ingredient_id}` — ingredient details and aliases
- `GET /api/recipes?skip=0&limit=20` — paginated recipes; optional repeated `ingredient_ids` filters to recipes containing any requested ingredient
- `GET /api/recipes/{recipe_id}` — recipe details, ingredients, and ordered steps
- `POST /api/recipes/recommend` — deterministic ingredient coverage, hard dietary/allergy filters, and weighted ranking
- `GET /api/recipes/search?q=...` — pgvector cosine semantic search, with explicit literal-search fallback when embeddings are unavailable
- `GET /api/admin/ingestion/status` — ingestion status; requires `X-Admin-Api-Key`
- `GET /api/admin/ingestion/unmatched` and `POST /api/admin/ingestion/unmatched/{id}/correct` — protected unresolved-ingredient review and correction
- `GET /docs` — interactive API documentation

## Frontend

In another terminal, from the repository root:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

The Vite server runs at <http://localhost:5173>. `VITE_API_BASE_URL` defaults to `http://localhost:8000`.

## Tests

Tests use `TEST_DATABASE_URL` when set, otherwise a local `recipe_db` development connection. Each test creates a uniquely named PostgreSQL schema and drops only that schema afterwards; it never drops or cleans the development database. Apply Alembic migrations first so the vector extension exists.

```bash
cd backend
# Optional: export TEST_DATABASE_URL to a dedicated test database URL.
pytest -v
```

The tests cover PostgreSQL/pgvector connectivity, model relationships and constraints, repository lookups, Redis's graceful status behavior, health/ingredient/recipe API responses, image validation and storage, mocked vision providers, exact canonical/alias normalization, YOLO/hybrid routing, prediction-versus-confirmed-inventory behavior, dataset loading and validation, quantity parsing, import deduplication, recipe matching, dietary filters, and semantic embedding lifecycle. The frontend production build can be checked with `cd frontend && npm run build`.

### Phase 4 recipe ingestion and recommendations

Apply migrations, seed ingredient aliases, then preview and import the local curated seed dataset:

```bash
cd backend
alembic upgrade head
python -m app.database.seed
python -m app.data_ingestion.ingestion_service --file ../datasets/curated/recipes.json --preview 2
python -m app.data_ingestion.ingestion_service --file ../datasets/curated/recipes.json --validate
python -m app.data_ingestion.ingestion_service --file ../datasets/curated/recipes.json --import --skip-embeddings
```

The ingestion CLI also accepts CSV, JSON, and JSONL. It preserves original ingredient descriptions and parsed amounts, links only exact canonical/alias matches (plus conservative singular/plural forms), and queues unknown names for review. Imports are transactional and skip duplicate source IDs or normalized recipe-name/ingredient combinations. Administrative status and ingredient correction endpoints are disabled unless `ADMIN_API_KEY` is configured.

Dataset metadata embedded in JSON or provided with `--dataset-source`, `--dataset-license`, and `--dataset-attribution` is retained in the ingestion run report. CSV/JSONL files can provide the same metadata through a sibling `.metadata.json` file. The importer does not download or scrape sources.

To enable vectors, install the declared `sentence-transformers` dependency and make the pinned model revision available locally; set `RECIPE_EMBEDDING_LOCAL_ONLY=false` only when model downloads are acceptable in that environment. Then run the import command without `--skip-embeddings`, or call `generate_recipe_embeddings` from a batch job. Recipe text hashes avoid repeat vectors and changed recipe text refreshes the existing vector for that model. The default `all-MiniLM-L6-v2` model returns 384 dimensions. If it cannot load, ingredient recommendations continue without a fabricated semantic score.

For example, to download the model on first use and embed/refresh all recipes in batches, run `RECIPE_EMBEDDING_LOCAL_ONLY=false python -m app.data_ingestion.embedding_service --batch-size 64` from `backend/`. This creates vectors only from the configured model's output.

The recipe page at `/recipes` submits user-confirmed ingredient names to the API. Dietary preferences are hard filters: only recipes explicitly tagged `true` qualify; missing tag metadata is treated as unknown and excluded. If an allergy name cannot be matched, the service returns no recipes rather than suggesting the list is safe. This is conservative ingredient filtering, not a medical safety guarantee.

### Local PostgreSQL port conflicts

If another PostgreSQL installation already owns `localhost:5432`, do not stop it or remove its data. Docker Desktop may publish its container on the machine's network interface instead; set the backend `DATABASE_URL` host to that interface address (on macOS, `ipconfig getifaddr en0`) and use the same host in `REDIS_URL` if port 6379 also conflicts. The checked-in example keeps the conventional `localhost` defaults for machines without those conflicts.
