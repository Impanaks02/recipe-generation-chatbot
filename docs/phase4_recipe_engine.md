# Phase 4: Recipe ingestion and recommendation

## Dataset sources and rights

`datasets/curated/recipes.json` is a small, locally authored development seed set. It has no external image URLs or nutrition estimates. No external RecipeNLG, Food.com, or scraped dataset was downloaded or imported because the project did not supply a verified dataset file and the usage rights/attribution for a particular release were not verified. Do not scrape websites. Before importing an external file, confirm that the specific dataset release permits the intended use and preserve its source, license, and attribution in the file metadata.

The optional embedding model defaults to `sentence-transformers/all-MiniLM-L6-v2`, pinned to commit `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Its model card identifies Apache-2.0 licensing and a 384-dimensional sentence vector: [official model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). Sentence Transformers documents `revision`, `local_files_only`, `encode`, and the dimension API in its [official model reference](https://sbert.net/docs/package_reference/sentence_transformer/model.html). Update the revision intentionally when changing model weights.

## Schema and migration

Phase 4 reuses `recipes`, `recipe_ingredients`, `recipe_steps`, `ingredients`, `ingredient_aliases`, and `recipe_embeddings`. Revision `c4f82d91e307` adds recipe source identifiers/URLs, raw and parsed ingredient descriptions, content hashes for embedding refresh, `unmatched_recipe_ingredients` for names that cannot be safely resolved, and `dataset_ingestion_runs` for import reports. Revision `d3bd1c401a62` adds a unique recipe/model key so concurrent or repeated embedding runs cannot create duplicate rows. Apply with `alembic upgrade head`; no applied migration is edited and the application does not create tables at startup.

`recipe_ingredients` rows reference canonical ingredient IDs. Unresolved source rows retain original text, parsed amount/unit/preparation, and optional status in the review table. Admins can map a pending row to an existing canonical ingredient; the correction creates the recipe relation and retains the review audit row. Ingredient records are never auto-created from imported spelling variations.

## Local ingestion

From `backend/`:

```bash
python -m app.data_ingestion.ingestion_service --file ../datasets/curated/recipes.json --preview 3
python -m app.data_ingestion.ingestion_service --file ../datasets/curated/recipes.json --validate
python -m app.data_ingestion.ingestion_service --file ../datasets/curated/recipes.json --import --skip-embeddings
```

The loader supports CSV, JSON arrays/objects, and JSONL; `--format` can override extension detection. Common field aliases such as `title`, `prep_time`, `directions`, and `NER` are accepted. List-like CSV values may be JSON or Python literal lists. Validation requires a name, ingredients, and at least one instruction. Invalid rows are reported and excluded; valid rows import in a database transaction. Duplicate source identifiers or equal normalized recipe names with equal canonical ingredient sets are skipped.

JSON metadata at the root (or under `metadata`) and a sibling `filename.ext.metadata.json` file are retained in the import run report. CSV/JSONL sources can pass `--dataset-source`, `--dataset-license`, and `--dataset-attribution`. The importer does not fetch or scrape data sources.

Amounts are parsed deterministically for ordinary numeric, decimal, mixed and fraction values, common units, optional markers, size notes, and comma-separated preparation notes. Uncertain text is kept intact; quantities and units are never inferred. Unmatched names stay in review rather than silently disappearing. `image_url` is imported only when an explicit image license and affirmative `image_license_verified` value are present.

## Normalization boundaries

Names are lowercased, whitespace and punctuation are cleaned, regular singular/plural forms are checked against canonical names and aliases, and aliases are read from PostgreSQL. Matching is exact after those transformations; no fuzzy or semantic ingredient merge occurs. Distinct entries such as coriander seeds/leaves, red/green chili, and milk/coconut milk remain distinct. Update the catalog and aliases through reviewed seed or migration workflows when a safe mapping is missing.

## Embeddings and semantic search

The configured default is a real Sentence Transformers model that emits 384-dimensional vectors, matching the existing pgvector column and HNSW cosine index. `generate_recipe_embeddings` builds text from recipe name, description, canonical ingredient names, cuisine, and meal type; processes batches; and stores the model ID, loaded model commit revision, and source-text SHA-256. Re-running with the same model revision and content skips existing vectors; changed text updates that model's row. A different model can maintain its own rows.

The default is local-only to keep app startup and recipe imports offline. Install `sentence-transformers`, pre-cache the configured model, or set `RECIPE_EMBEDDING_LOCAL_ONLY=false` where network model downloads are allowed. Embedding failure does not block ingredient matching. Recommendations omit the semantic component when no vectors/model are available; `/api/recipes/search` reports `lexical_fallback` with null similarity rather than presenting literal matches as semantic results. Embedding generation uses model inference, never random vectors.

With the configured model files available, generate vectors for the catalog with `RECIPE_EMBEDDING_LOCAL_ONLY=false python -m app.data_ingestion.embedding_service --batch-size 64` from `backend/`. This retries missing or changed content and leaves unchanged vectors alone.

## Matching and score

Required canonical ingredients are deduplicated by ingredient ID. Coverage is matched required IDs divided by required IDs, including unresolved required review rows as missing. Optional ingredients are returned separately and do not lower coverage. With the default weights:

`Score = 0.50 × coverage + 0.20 × semantic similarity + 0.15 × preference match + 0.15 × prep-time suitability`

All available components are in `[0, 1]`; if semantic, preferences, or preparation metadata are unavailable, their weights are omitted and the remaining weights are renormalized. This preserves ingredient matching without inventing a semantic value. The API displays coverage as a percentage and score as a normalized ranking value. Explanations list available, missing, and optional ingredients.

Cuisine and meal preferences affect rank. `max_preparation_time` filters out recipes with an unknown or over-limit preparation time. Supported dietary restrictions are vegetarian, vegan, gluten-free, dairy-free, egg-free, high-protein, and low-carb. Each is a hard filter: only an explicit `true` tag qualifies. Missing or unknown tags exclude that recipe. Allergy names must resolve to catalog ingredients; a known allergy filters recipes containing that ingredient and any recipe with unresolved ingredient rows. An unresolved allergy yields no recommendations. This does not establish medical safety or address cross-contamination.

## APIs

- `GET /api/recipes`: pagination (`skip`, `limit`, `total`), name search, ingredient IDs, cuisine, meal type, difficulty, and max prep-time filters.
- `GET /api/recipes/{recipe_id}`: recipe, canonical ingredients with amounts, method, dietary tags, source, and unresolved ingredient notes.
- `POST /api/recipes/recommend`: ingredient names, dietary preferences, allergies, optional cuisine/meal preferences, max preparation time, and result limit.
- `GET /api/recipes/search?q=...`: vector cosine search; explicit literal name/description fallback if the model or vectors are unavailable.
- `GET /api/admin/ingestion/status`: latest import runs, recipe/vector counts, and unresolved ingredient count.
- `GET /api/admin/ingestion/unmatched`: paginated pending ingredient review.
- `POST /api/admin/ingestion/unmatched/{review_id}/correct`: maps a pending source item to an existing canonical ingredient ID.

Admin routes require `ADMIN_API_KEY` configured on the backend and the `X-Admin-Api-Key` header. They return 503 while the key is unset and do not expose credentials.

## Tests

From `backend/`, after applying migrations and configuring an isolated test connection if desired:

```bash
pytest -q
```

Tests use isolated temporary PostgreSQL schemas. Embedding tests use a deterministic mocked encoder, not fake application data; they verify vector dimensions, idempotence, content refresh, cosine search, and unavailable-model behavior. Provider or dataset licensing is not simulated as an external fact.
