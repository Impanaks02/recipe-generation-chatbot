# Phase 5: AI recipe generation

## Provider configuration

Set `LLM_PROVIDER=gemini` (the default) or `LLM_PROVIDER=openai`, then configure only the selected provider's API key. Set `GEMINI_MODEL`, `OPENAI_MODEL`, `LLM_TEMPERATURE`, `LLM_REQUEST_TIMEOUT_SECONDS`, and `LLM_MAX_RETRIES` as needed. Provider selection is per application configuration: a request calls one provider and never falls back to a second paid provider. Keys remain server-side. The existing `AI_PROVIDER` and vision model settings continue to control Phase 3 vision behavior independently.

## Retrieval and validation

The generation preview normalizes confirmed ingredient names with the existing exact canonical/alias normalizer. RAG searches existing recipe embeddings using the configured 384-dimensional embedding model and falls back to literal database references if embeddings are unavailable. References are filtered by the requested cuisine, verified dietary tags, and known time limits before prompt construction. The returned `used_rag` flag and recipe IDs reflect actual selected database rows; an empty result is allowed and explicitly marked.

The provider returns a Pydantic structured recipe draft. Backend code recalculates ingredient statuses against the canonical catalog and validates cuisine, servings, difficulty, time, and recognized allergy/diet constraints. Unknown ingredient composition is not certified as safe. One bounded correction call is made to the already selected provider when deterministic validation fails. Nutrition data is not requested or stored.

Generated results live in `generated_recipes`, separate from curated recipes. Refinements use the saved original request constraints and create a new generated result. The application has no authenticated-user dependency, so this phase exposes UUID retrieval and does not add an unauthenticated history listing endpoint.

## API

- `POST /api/recipes/generate/preview`: normalized ingredients and retrieved reference summary; no LLM call.
- `POST /api/recipes/generate`: generate, validate, and persist a result.
- `POST /api/recipes/generate/refine`: body `{ "generation_id": "...", "instructions": "..." }`; original constraints are retained.
- `GET /api/recipes/generated/{generation_id}`: retrieve a stored generated result.

## Migration and running

From `backend/` run `alembic upgrade head`, then start the API with `uvicorn app.main:app --reload`. Apply the migration before using generation persistence. Configure secrets in the backend environment; never put provider keys in frontend variables.

## Tests and cost

Run backend tests with `pytest`. Tests mock provider SDK calls; unit tests should never incur provider cost. Preview performs retrieval only. Generation/refinement calls only the selected provider. A request may include configured transient retries and at most one correction request. No personalized generation response is cached.

## Known limitations

RAG has only the curated/imported recipes present in the database. Dietary and allergen validation is conservative and limited to known canonical ingredient metadata; it cannot certify cross-contamination, product formulation, or medical safety. There is no authenticated user history list until the application has an authentication system. Recipe generation requires a configured provider key and was not exercised against a live provider during implementation verification.
