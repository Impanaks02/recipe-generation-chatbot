# Visual Recipe Assistant ("Pantry to plate")

Take a photo of your fridge or pantry, and the app tells you which ingredients it can see, lets you correct the list, then suggests dishes you can cook (with photos and what's still missing), and can generate a brand-new recipe with AI. Signed-in users also get a pantry, favorites, recipe history, a saved profile (diet, allergies) and a streaming cooking chat.

```
 photo ──► detect ingredients ──► you review/confirm ──► dishes you can make ──► AI recipe / chat
          (YOLO + vision LLM)     (editable list)        (ranked, with photos)    (validated)
```

## Quick start

After creating `.env` and `backend/.env` (see [Configuration](#configuration)):

```bash
./run.sh          # databases + migrations + backend (:8000) + frontend (:5173); Ctrl+C to stop
./run.sh test     # backend, data-pipeline and frontend tests
./run.sh down     # stop the Docker containers (data is kept)
```

Then open <http://localhost:5173> (app), <http://localhost:8000/docs> (API docs) or <http://localhost:8080> (Adminer, DB viewer).
Try it: sign up at `/signup` → upload an ingredient photo on the home page → confirm the ingredients → pick a dish from "Dishes you can make".

## What has been built, phase by phase

The project grew in phases. Phases 1-5 match the original design documents in `docs/`; phases 6-7 group the later work.

### Phase 1 - Foundation
**What happens:** a FastAPI app starts with CORS for the React dev server, a `/api/health` endpoint that reports PostgreSQL, pgvector and Redis independently (the API still starts if one is down), and Docker Compose provides PostgreSQL 16 + pgvector, Redis 7 and Adminer. The React/Vite client and `./run.sh` runner were set up here.

### Phase 2 - Data model and starter data
**What happens:** Alembic migrations create 18 tables (users, preferences, ingredients and aliases, pantry/inventory, detections, uploaded images, recipes with ingredients/steps/embeddings, substitutions, chat sessions/messages, favorites, generated recipes). A seed script loads the ingredient catalog (aliases like "capsicum" = "bell pepper"), starter recipes and substitution pairs. Schema changes are owned by Alembic only.

### Phase 3 - Image recognition and confirmation
**What happens when you upload a photo:**
1. **Upload** (`POST /api/images/upload`): the real file contents are validated (not just the extension), EXIF-rotated, converted to RGB, resized to at most 1536 px and re-saved as JPEG in private storage under a random UUID. Limits: 10 MB, 40 MP, per-IP rate limit.
2. **Detect** (`POST /api/ingredients/detect/hybrid`): two detectors run.
   - **YOLO** (a model trained on ~30 ingredient classes) returns boxes for things it knows, fast and offline.
   - **Vision LLM** (Gemini `gemini-3.5-flash-lite`, or OpenAI) names everything else it sees, including staples like onion, egg and milk and clearly readable spice jar labels. In hybrid mode it always runs (`HYBRID_ALWAYS_RUN_VLM=true`), because YOLO alone only knows its 30 classes.
3. **Merge:** names are normalised to the ingredient catalog (exact canonical/alias match, no fuzzy guessing). Duplicate boxes collapse into one entry with a count ("tomato x7"), and YOLO + vision sightings of the same ingredient are combined. Names not in the catalog stay visible and are flagged "Needs review".
4. **Confirm** (`POST /api/ingredients/confirm`): predictions are only suggestions. Nothing enters your pantry until you confirm. For signed-in users the confirmed ingredients are saved to the pantry automatically; the user comes from the login token, so a forged `user_id` is rejected with 403.

Confidence values are model-reported, not calibrated probabilities. Tests mock the AI providers, so they make no paid calls.

### Phase 4 - Recipe ingestion and recommendations
**What happens:**
- An ingestion CLI (`python -m app.data_ingestion.ingestion_service`) imports recipes from CSV/JSON/JSONL, keeps the original ingredient text, links only exact canonical/alias matches, queues unknown names for admin review and skips duplicates.
- Each recipe gets a 384-dimension embedding (`all-MiniLM-L6-v2`) stored in pgvector.
- `POST /api/recipes/recommend` scores recipes by **ingredient coverage** (what share of the recipe you already have), semantic similarity, time and preferences. Dietary choices (vegan, vegetarian, gluten-free, ...) and allergies are **hard filters**: a recipe must be explicitly tagged compatible, and an unrecognised allergy returns nothing instead of pretending it is safe. If embeddings are unavailable, ranking continues without a fake semantic score.
- Each result lists matched and missing ingredients, and `GET /api/recipes/search` offers semantic search.

### Phase 5 - AI recipe generation
**What happens when you press "Generate":**
1. Your ingredients are normalised, then similar recipes from the database are retrieved (RAG) as references (filtered by cuisine, diet and time).
2. The LLM (Gemini or OpenAI) returns a structured recipe draft, schema-validated.
3. **Backend validation** re-checks it: no declared allergen or excluded ingredient, dietary rules hold (unknown ingredients are rejected rather than assumed safe), every ingredient is in the catalog, and the method text doesn't mention an ingredient missing from the list. One correction call is made if validation fails.
4. The result is saved (`generated_recipes`) and can be refined ("make it spicier") as a new saved entry.

Details: [docs/phase5_ai_recipe_generation.md](docs/phase5_ai_recipe_generation.md).

### Phase 6 - Training the ingredient detector
**What happens:** `data-pipeline/` downloads public ingredient datasets, extracts, validates and de-duplicates them, maps their labels to one class list and consolidates them into a YOLO dataset. A Colab notebook (`data-pipeline/notebooks/train_yolo_colab.ipynb`) downloads the data itself and trains a `yolo11n` model on a free GPU in about 12-15 minutes. The result (`datasets/ingredients/models/best.pt`, git-ignored) detects 30 classes at test mAP50 0.565 (see [docs/model_evaluation.md](docs/model_evaluation.md) for per-class results and caveats). The backend refuses weights whose class names don't match `datasets/ingredients/data.yaml`. `data-pipeline/scripts/build_benchmark_set.py` builds a held-out kitchen-photo benchmark.

### Phase 7 - The product layer (accounts, pantry, chat and more)
| Feature | What exactly happens | Where |
|---|---|---|
| **Accounts** | Sign up / log in / out with bcrypt-hashed passwords and a JWT in an HttpOnly cookie (or Bearer header). Upload, detect and confirm take the user from the token. | `/login`, `/signup`, `/api/auth/*` |
| **Profile** | Saves dietary preferences, allergies, cuisines, max cooking time, servings and skill level; the recipe finder and home suggestions are pre-filled and filtered with them. | `/profile`, `/api/users/me/preferences` |
| **Pantry** | Add ingredients by free text (matched to the catalog, 422 if unknown), edit quantity, unit and expiry, expiry badges, one-click "Find recipes with my pantry". Photo confirmations land here. | `/pantry`, `/api/pantry` |
| **Dishes you can make** | As soon as ingredients are detected, the home page shows ranked dishes with photo, coverage %, what's missing and substitution hints; refreshes when you edit or confirm, and links to AI generation. | home page |
| **Dish photos** | Real Wikipedia photos for 15 of the 21 built-in recipes (exact article matches only, via `backend/scripts/fetch_recipe_images.py`); a placeholder tile otherwise. AI-generated recipes have no photo yet. | cards, details, favorites |
| **Substitutions** | 69 curated pairs (ratio + note). Under "Still needed" a missing item shows an alternative, preferring things you already have and never suggesting an allergen. | `GET /api/ingredients/substitutions` |
| **Masalas and spices** | 29 spice/masala catalog entries with regional aliases (garam, chole, sambar, tandoori masala, hing, amchur, ...), "make your own" blends, and 6 masala recipes. | seed data, `data/masala_blends.py` |
| **Favorites** | Save or unsave any recipe and see them on one page. | `/favorites`, `/api/favorites` |
| **Recipe history** | Every AI recipe (and refinement) you generate is saved, private to you, with paging and delete. | `/history`, `/api/recipes/generated` |
| **Chat** | Saved chat sessions; replies stream live (SSE) from Gemini or OpenAI with your allergies and ingredients in the prompt; 60 s reply cap; partial replies kept if a reply breaks. | `/chat`, `/api/chat/*` |
| **Multilingual** | Language switcher for English, Hindi, French, Kannada and Tamil. The whole interface, ingredient names, built-in recipes and substitution notes are translated; chat answers in your language; ingredient names typed in any of these languages are recognised (also for allergies). AI recipes are generated and safety-checked in English, then translated for display (cached). The browser sends `Accept-Language`; the API also accepts `?lang=`. | `frontend/src/i18n/`, `backend/app/core/i18n.py`, `backend/app/data/translations/` |
| **Model fallback** | If `GEMINI_MODEL` is slow (over 20 s), overloaded, rate limited or unreachable, chat and generation automatically retry on `GEMINI_FALLBACK_MODEL` (chat only switches before any text was sent). | `ai/providers/` |
| **Rate limits** | Per-user (or per-IP when signed out) limits on upload, chat and generation, Redis-backed with an in-process fallback. | `core/rate_limit.py` |

## Languages (English, Hindi, French, Kannada, Tamil)

Use the language switcher in the nav bar (and on the sign-in pages). Your choice is remembered; on a first visit the browser language is used if supported.

| What | Status |
|---|---|
| Interface (314 strings: every page, button and message) | translated in all 4 languages |
| Ingredient names (105) | translated in all 4 languages |
| Built-in recipes (name, description, steps, ingredient names) | 18 of 21 recipes in all 4 languages; 3 recipe/language pairs show English |
| Substitution notes | 66 of 69 in all 4 languages; 3 show English |
| Chat | answers in the selected language |
| AI-generated recipes | generated and safety-checked in English, then translated for display and cached per language |
| Typing ingredients or allergies in any of the 5 languages | recognised (e.g. "टमाटर", "ಟೊಮೆಟೊ", "தக்காளி", "tomate", "œufs" all resolve to the right ingredient) |

How it works:

- **Interface:** every page uses translation keys from `frontend/src/i18n/<code>.json`. English (`en.json`) is the source. The browser sends the language in the `Accept-Language` header (the API also accepts `?lang=`), and cached data refreshes when you switch.
- **Catalog content:** ingredient names, recipe text and substitution notes live in `backend/app/data/translations/*.json`, are loaded into the database by the seed (`apply_translations`), and are served per request language. Anything not translated falls back to English rather than showing blanks.
- **Recipe generation stays English internally:** the allergy and diet validator checks the English ingredient catalog, so a recipe is generated and validated in English and only the *display* is translated. Translation can never weaken a safety check. A refinement instruction written in another language is first translated to English so that "without onion" or "make it vegan" is still enforced.
- **Translating content:** `python backend/scripts/translate_content.py` (LLM based, resumable, paces itself for the free Gemini limit of about 15 requests/minute). It rejects outputs in the wrong script, and `--repair-ui` / `--repair-content` re-translate flagged entries. Run it after adding recipes or ingredients, or to fill the few remaining gaps.
- **To add a language:** add it to `LANGUAGES` in `backend/app/core/i18n.py` and `frontend/src/i18n/languageState.ts`, create `<code>.json`, import it in `frontend/src/i18n/index.tsx`, then run the translation script.

Limits: all translations are machine-generated and **not reviewed by native speakers** (a first pass found and fixed some wrong-script glitches, so expect some awkward cooking terms); backend error messages and the masala-blend instructions are still English; the first view of a new AI recipe in another language takes a few extra seconds to translate; Latin-script typing of Indian names (e.g. "tamatar") is not recognised yet.

## Pages

`/` home (upload, detection, dish suggestions) - `/recipes` recipe finder + AI generation - `/recipes/:id` details - `/chat` - `/pantry` - `/history`, `/history/:id` - `/favorites` - `/profile` - `/login`, `/signup`

## Known limitations

- The YOLO model is under-trained (7 epochs): weak on bean, courgette, radish, pepper and cherry, and it has no staples such as onion, potato or egg; the vision LLM covers those.
- The recipe catalog is small (21 recipes, mostly Indian), so unusual ingredient sets get thin suggestions.
- Substitution pairs, masala blends and masala recipes are unreviewed drafts (`is_verified=false`). Allergen exclusion works by ingredient name only. This is not medical advice.
- 6 recipes and all AI-generated recipes show a placeholder instead of a photo (no image-generation quota on the current Gemini key).
- Machine-translated content (Hindi, French, Kannada, Tamil) has not been reviewed by native speakers.
- Not yet checked visually in a browser: the pages added in Phase 7 are covered by build and API tests only.
- Roadmap and open items: [ROADMAP.md](ROADMAP.md).

## Project layout

```text
recipe-generation-chatbot/
├── backend/          FastAPI app, Alembic migrations, backend tests, helper scripts
├── frontend/         React + Vite web client
├── data-pipeline/    dataset download/inspection scripts, Colab training notebook, tests
├── datasets/         local dataset files and model weights (large files are git-ignored)
├── docs/             design, dataset and model-evaluation documentation
├── docker-compose.yml  PostgreSQL + pgvector, Redis, Adminer
├── ROADMAP.md        checklist of done and planned work
└── run.sh            one-command local runner
```

## Technology stack

- Frontend: React 18, TypeScript, Vite, Tailwind CSS, React Router 7, Axios, TanStack Query, Zustand
- Backend: Python 3.12, FastAPI, Pydantic Settings, SQLAlchemy 2, Alembic, psycopg 3, bcrypt, PyJWT
- Infrastructure: PostgreSQL 16 with pgvector, Redis 7, Docker Compose, Adminer
- AI: Gemini and OpenAI adapters (chat, vision, recipe generation), Ultralytics YOLO, sentence-transformers

## Configuration

Copy `.env.example` to `.env` and `backend/.env.example` to `backend/.env`. The most important settings in `backend/.env`:

| Setting | Purpose |
|---|---|
| `AI_PROVIDER` | `gemini`, `openai` or `none` (vision LLM; `none` = YOLO only) |
| `LLM_PROVIDER` | provider for chat and recipe generation (`gemini` default) |
| `GEMINI_API_KEY`, `OPENAI_API_KEY` | provider keys (server-side only, never committed) |
| `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL`, `GEMINI_PRIMARY_TIMEOUT_SECONDS` | main model, automatic fallback, and how long the main model gets (default 20 s) |
| `GEMINI_VISION_MODEL` | fast vision model (default `gemini-3.5-flash-lite`) |
| `HYBRID_ALWAYS_RUN_VLM` | always add the vision LLM to YOLO results (default `true`) |
| `YOLO_MODEL_PATH`, `YOLO_DATA_CONFIG` | detector weights and class list |
| `JWT_SECRET` | signs login tokens; if unset an ephemeral key is used and logins reset on restart |
| `CHAT_RATE_LIMIT_PER_MINUTE`, `GENERATION_RATE_LIMIT_PER_MINUTE`, `UPLOAD_RATE_LIMIT_PER_MINUTE` | request limits |
| `ADMIN_API_KEY` | enables the admin ingestion endpoints |

Restart the backend after editing `.env`; uvicorn's reload does not watch it.

## Database architecture

Eighteen SQLAlchemy tables cover users and preferences, ingredient masters and aliases, user inventory and detections, uploaded images, recipes and recipe ingredients/steps/embeddings, unresolved recipe ingredients, ingestion runs, substitutions, chat sessions/messages, favorites, and AI-generated recipes. UUIDs identify users, recipes, sessions, messages, detections, uploads, and ingestion runs; ingredient master rows use integer IDs. User password values are represented only by `password_hash`. Uploaded image contents are not stored in PostgreSQL; detections hold a private storage key.

Recipe vectors use `vector(384)` and an HNSW cosine-distance index. Phase 4 generates real vectors with the configured Sentence Transformers model; it never inserts synthetic values. The Phase 2 seed script still does not create embeddings. Flexible preference and model metadata use PostgreSQL JSONB. Relationships and delete behavior are declared in the model layer under `backend/app/models/`.

## Start and stop infrastructure

Copy the root environment template once and set a non-default local password before using this for anything beyond local development:

```bash
cp .env.example .env
# edit .env and set POSTGRES_PASSWORD

docker compose up -d
docker compose ps
```

This starts PostgreSQL at `localhost:5433`, Redis at `localhost:6380`, and Adminer at <http://localhost:8080>. Adminer server name is `postgres`; use the configured PostgreSQL user, password, and database `recipe_db`.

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

The hybrid route runs the ingredient-specific YOLO model and, by default, also the configured vision LLM, then merges the results into one entry per ingredient. It does not average confidence scores or assume predictions represent the same object. Trained weights are installed at `datasets/ingredients/models/best.pt` (git-ignored); if they are missing YOLO reports unavailable and the vision LLM carries detection. `datasets/ingredients/data.yaml` lists the model's 30 classes; see `datasets/ingredients/README.md` and `docs/model_evaluation.md`.

Select `AI_PROVIDER=gemini`, `openai`, or `none`; set the corresponding backend-only API key and model in `backend/.env`. `none` disables VLM use. Gemini and OpenAI provider calls use structured outputs, schema validation, request timeouts, and one bounded retry for transient errors. Tests mock provider responses, so they do not make paid calls. Provider confidence is stored as model-reported metadata, not a calibrated probability.

The API flow is `POST /api/images/upload`, then `POST /api/ingredients/detect/hybrid` (or `/vlm` or `/yolo`) with the returned `image_id`, review via `GET /api/ingredients/detections/{detection_id}`, then `POST /api/ingredients/confirm` with database ingredient IDs. `GET /api/ingredients` supplies canonical choices. Unknown names remain visible for review; only canonical ingredient IDs can be confirmed. Predictions are stored in `ingredient_detections`; they do not enter `user_ingredients` unless the user explicitly confirms them. Anonymous confirmations update the detection record only; for signed-in users the confirmed subset is written to the pantry (the user is taken from the login token). A retention cleanup function is available at `app.services.image_retention.remove_expired_uploads`; schedule it with your deployment's job runner to enforce `IMAGE_RETENTION_DAYS`.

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

Interactive docs at `GET /docs`. "Auth" means a login cookie or Bearer token is required. Send `Accept-Language: hi|fr|kn|ta|en` (or `?lang=`) to get recipe text, ingredient names, substitution notes and chat replies in that language.

- **Health:** `GET /api/health` - PostgreSQL, pgvector and Redis status
- **Auth:** `POST /api/auth/signup`, `/login`, `/logout`; `GET /api/auth/me`
- **Profile:** `GET/PUT /api/users/me/preferences` (auth)
- **Images and detection:** `POST /api/images/upload`; `POST /api/ingredients/detect/hybrid|vlm|yolo`; `GET /api/ingredients/detections/{id}`; `POST /api/ingredients/confirm`
- **Ingredients:** `GET /api/ingredients`, `GET /api/ingredients/{id}`, `GET /api/ingredients/substitutions?names=&have=&exclude=`
- **Pantry (auth):** `GET/POST /api/pantry`, `PATCH/DELETE /api/pantry/{id}`
- **Recipes:** `GET /api/recipes`, `GET /api/recipes/{id}`, `GET /api/recipes/cuisines`, `GET /api/recipes/search?q=`, `POST /api/recipes/recommend`
- **AI generation:** `POST /api/recipes/generate/preview`, `/generate`, `/generate/refine`
- **Generation history (owner only):** `GET /api/recipes/generated`, `GET/DELETE /api/recipes/generated/{id}`
- **Favorites (auth):** `GET /api/favorites`, `GET /api/favorites/ids`, `PUT/DELETE /api/favorites/{recipe_id}`
- **Chat (auth):** `GET/POST /api/chat/sessions`, `GET/DELETE /api/chat/sessions/{id}`, `POST /api/chat/sessions/{id}/messages` (SSE stream: `token`, `done`, `error` events)
- **Admin (needs `X-Admin-Api-Key`):** `GET /api/admin/ingestion/status`, `GET /api/admin/ingestion/unmatched`, `POST /api/admin/ingestion/unmatched/{id}/correct`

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

The tests cover PostgreSQL/pgvector connectivity, model relationships and constraints, repository lookups, Redis's graceful status behavior, health/ingredient/recipe API responses, image validation and storage, mocked vision providers, exact canonical/alias normalization, YOLO/hybrid routing, prediction-versus-confirmed-inventory behavior, dataset loading and validation, quantity parsing, import deduplication, recipe matching, dietary filters, and semantic embedding lifecycle. Current totals: 167 backend, 11 data-pipeline and 20 frontend tests (`./run.sh test` runs all three). They also cover auth, chat streaming, pantry, favorites, preferences, substitutions, generation history, the Gemini model fallback, detection merging and the recipe validator. The frontend production build can be checked with `cd frontend && npm run build`.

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
