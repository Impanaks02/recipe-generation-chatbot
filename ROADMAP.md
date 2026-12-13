# Roadmap & Checklist

Tick items off (`[x]`) as they land. Items are grouped by area and ordered roughly by priority inside each group.
**P1** = needed before showing this to anyone, **P2** = makes it a real product, **P3** = polish / nice to have.

Status as of 2026-11-29: image upload → ingredient detection → confirmation → recommendations → AI generation works end to end.
The database already has tables for users, chat, favorites and substitutions, but **no API or UI uses them yet**. That's the biggest gap.

---

## 0. Status check (2026-11-30)
**Verified working:** auth, chat streaming (Gemini), YOLO detection, hybrid detection, recommendations (with semantic ranking), AI recipe generation, frontend build, all tests.
**Fixed during this check:** recipe generation was broken with Gemini (schema rejected as "too many states"); the default Gemini model name didn't exist; the YOLO result crashed the API (duplicate `BoundingBox` classes).
**Open items:** `AI_PROVIDER=none` in `backend/.env` disables the vision-LLM fallback (needed for staples YOLO can't detect, e.g. onion/potato/egg). YOLO model is under-trained (12 min); retrain longer for better accuracy (see `docs/model_evaluation.md`).

---

**Re-check (2026-12-07):** all features verified live; fixed paneer being rejected for vegetarian/egg-free/gluten-free generation; added the Gemini fallback above (146 backend tests).

---

## 1. Core product features

### Chatbot (the project is a "chatbot", but there is no chat yet)
- [x] **P1** Chat API: `/api/chat/sessions` (create/list/get/delete) + `POST /sessions/{id}/messages` (auth required, per-user, history + context in prompt)
- [x] **P1** Chat page in the frontend (`/chat`: session sidebar, message list, input, loading state)
- [x] **P1** Stream LLM replies (SSE, with a reply timeout; Gemini + OpenAI)
- [ ] **P2** Chat can call existing tools: detect ingredients, recommend recipes, generate/refine a recipe
- [ ] **P2** Keep conversation context (dietary prefs, allergies, chosen recipe) per session
- [ ] **P3** Suggested follow-up prompts ("make it spicier", "no oven", "for 2 people")

### Users & accounts
- [x] **P1** Sign up / log in / log out (bcrypt + JWT in an HttpOnly cookie or Bearer header; `/api/auth/*`, AuthPage)
- [x] **P1** Protect user-specific endpoints; attach `user_id` to confirmations automatically (token identity wins; spoofed `user_id` → 403)
- [x] **P2** Profile page (`/profile`): dietary preferences, allergies, cuisines, time, servings, skill saved to `user_preferences`; prefilled in the recipe finder
- [x] **P2** Pantry page (`/pantry`, `/api/pantry`): add by free-text name, edit quantity/unit/expiry inline, remove, expiry badges, "Find recipes with my pantry" (not yet checked visually in a browser)
- [ ] **P3** Password reset, OAuth (Google) login

### Recipes
- [x] **P2** Favorites: save/unsave button on recipes + `/favorites` page (`/api/favorites`)
- [x] **P2** Generated-recipe history per user: recipes link to their creator (migration `f7a1c3d9b2e5`), `GET/DELETE /api/recipes/generated`, private to the owner, `/history` + `/history/:id` pages, refinements saved as their own entries (signed-out generations still work, just aren't saved to an account)
- [x] **P2** Ingredient substitutions: 39 curated pairs seeded (drafted, not chef-reviewed, `is_verified=false`), `GET /api/ingredients/substitutions` (prefers what you have, honours allergy exclusions), hint under "Still needed" on recipe cards
- [x] **P2** Masalas & spices (requested): 29 catalog entries with regional aliases (garam/chole/sambar/biryani/tandoori masala, chili/coriander/cumin powders, hing, amchur, kasuri methi, ghee…), 30 masala/spice substitutions, "make your own" DIY blends (6, approximate/unreviewed), 6 masala recipes, vision prompt for readable spice jars, generation-validator fixes (garlic cloves vs the spice, "cumin powder" vs cumin, tamarind, hing)
- [ ] **P2** Serving-size scaling with automatic quantity conversion
- [ ] **P3** Shopping list from missing ingredients (copy / share)
- [ ] **P3** Nutrition estimate per recipe (calories, protein, carbs, fat)
- [ ] **P3** Ratings & notes on recipes; step-by-step "cook mode" with timers
- [ ] **P3** Weekly meal planner

### Vision / detection
- [x] **P1** Train YOLO weights: trained on Colab (yolo11n, 30 classes), installed at `datasets/ingredients/models/best.pt`; `data.yaml` synced; 19 missing classes added to the ingredient seed; verified live (87% of true ingredients found on 200 held-out test images)
- [x] **P2** Evaluate the model: test mAP50 0.565 / mAP50-95 0.332, per-class table and caveats in `docs/model_evaluation.md`
- [x] **P1** Fridge photos: hybrid detection always runs the vision LLM (YOLO only knows ~30 classes) and merges duplicate boxes into one entry per ingredient with a count ("tomato ×7")
- [x] **P2** Dish photos on recipe cards, detail and favorites pages: real Wikipedia photos for 15 of 21 seed recipes (`backend/scripts/fetch_recipe_images.py`), placeholder tile otherwise
- [x] **P1** Home page: "Dishes you can make" appears automatically under the upload as soon as ingredients are detected (refreshes on confirm/edit, honours saved allergies/diet), with photos, coverage and substitution hints, plus a "Generate a custom recipe with AI" link
- [ ] **P2** Photos for AI-generated recipes and the remaining 6 seed recipes (needs image-generation quota on the Gemini key, or a Pexels/Unsplash key)
- [ ] **P2** Multiple images per detection; camera capture on mobile
- [ ] **P3** Draw bounding boxes on the uploaded image in the review screen

### Multilingual (requested: Hindi, French, Kannada, Tamil)
- [x] **P1** Language switcher (English, हिन्दी, Français, ಕನ್ನಡ, தமிழ்) in the nav bar and on the sign-in pages; choice remembered, browser language used on first visit; 314 interface strings translated (`frontend/src/i18n/*.json`)
- [x] **P1** Ingredient names understood in all 5 languages (aliases): typing "टमाटर", "ಟೊಮೆಟೊ", "தக்காளி" or "tomate"/"œufs" resolves to the right ingredient, including in allergy fields; ingredient names are displayed in the active language
- [x] **P1** Built-in recipes (names, descriptions, steps, ingredient names) and substitution notes translated and served per `Accept-Language`
- [x] **P1** Chat replies in the selected language; AI-generated recipes are generated and safety-validated in English, then translated for display (cached per language; refinement instructions are translated to English before the diet/exclusion checks)
- [x] **P2** Content translation pipeline: `backend/scripts/translate_content.py` (LLM, resumable, rate-limit aware) + `apply_translations` in the seed
- [ ] **P2** Finish the last gaps (3 recipe/language pairs, 3 substitution notes: `python backend/scripts/translate_content.py --repair-content`) and get a native-speaker review of all machine translations (hi/fr/kn/ta), especially cooking terms
- [ ] **P2** Translate backend error messages and the "make your own masala" blend text (still English)
- [ ] **P3** Romanised input ("tamatar", "pyaaz"), regional ingredient names, voice input in each language

### Proposed new features (⏳ awaiting your approval - I will not start these until you say yes)
- [ ] **P2** "What can I cook right now?" mode: rank recipes by % of ingredients already in the pantry
- [ ] **P2** Dietary / allergy filter badges on every recipe (vegan, gluten-free, nut-free) computed from ingredients
- [ ] **P2** Voice input for the chat (browser Web Speech API) - handy while cooking
- [ ] **P2** Expiry-aware suggestions: prioritize pantry items expiring soon ("use it up" recipes)
- [ ] **P3** Export a recipe as PDF / printable card, and share via link
- [ ] **P3** Leftover-aware / budget-aware generation ("under $10", "15 minutes")
- [ ] **P3** Grocery-delivery deep links from the shopping list
- [ ] **P3** Recipe photo-to-recipe: upload a photo of a finished dish and get a similar recipe

---

## 2. Performance
- [x] Validator: substring prefilter before the per-ingredient regex
- [x] VS Code: exclude `datasets/`, `.venv`, `node_modules` from watchers and search
- [x] **P1** Load the SentenceTransformer model once at startup (background warm-up in `app/main.py`)
- [ ] **P2** Cache the ingredient catalog / normalizer lookups (Redis or in-process with TTL)
- [ ] **P2** Functional indexes for `lower(trim(cuisine))`, `lower(meal_type)`, `lower(difficulty)` or store normalized columns
- [ ] **P2** Cache recommendation results in Redis keyed by request hash
- [ ] **P3** Avoid the extra `COUNT(*)` subquery on every recipe list page (keyset pagination or cached count)
- [ ] **P3** Frontend: lazy-load routes, compress images client-side before upload

---

## 3. Code quality & tooling
- [x] **P1** Upgrade the backend venv to **Python 3.12** (run.sh: `PYTHON=/opt/homebrew/bin/python3.12`)
- [ ] **P2** Add `ruff` (lint + format) and `mypy` for the backend
- [ ] **P2** Add ESLint + Prettier for the frontend
- [ ] **P2** `pre-commit` hooks running the linters and tests
- [ ] **P2** Pin backend dependencies (lock file via `pip-tools` or `uv`)
- [ ] **P3** Frontend component tests (Vitest + Testing Library); only 4 service tests exist today
- [ ] **P3** End-to-end test (Playwright): upload → confirm → recommend → generate

---

## 4. DevOps & deployment
- [ ] **P2** Production config: `DEBUG=false`, strict CORS origins, secrets from env only
- [ ] **P2** Deploy (e.g. Render / Railway / Fly.io for the API, Vercel / Netlify for the frontend)
- [ ] **P3** Structured logging + error tracking (Sentry)
- [ ] **P3** Scheduled job for `image_retention.remove_expired_uploads`

---

## 5. Security
- [x] **P1** No `.env` file committed (verified: none tracked, none in git history, all git-ignored, no key-like strings in tracked files). Existing keys are kept as-is by choice
- [x] **P1** `ADMIN_API_KEY` / `POSTGRES_PASSWORD`: keeping the existing values by choice (revisit before any public deploy)
- [x] **P2** Gemini model fallback: if `GEMINI_MODEL` is slow (>20s), overloaded (503), rate-limited or unreachable, chat and recipe generation retry on `GEMINI_FALLBACK_MODEL` (default `gemini-2.5-flash`); chat only switches before any text is streamed
- [x] **P2** Rate-limit generation/chat endpoints (per user when signed in, else per IP; Redis with in-process fallback; `CHAT_RATE_LIMIT_PER_MINUTE`, `GENERATION_RATE_LIMIT_PER_MINUTE`)
- [ ] **P2** Per-user quotas on paid LLM calls
- [ ] **P3** Security headers, dependency vulnerability scanning (`pip-audit`, `npm audit`)

---

## 6. UI / UX
- [x] **P2** Navigation bar + shared layout across Home / Recipes / Details / Chat / Favorites / Profile (verified by build + route checks; not yet checked visually in a browser)
- [ ] **P2** Loading skeletons, empty states and friendly error messages everywhere
- [ ] **P2** Mobile-responsive pass
- [ ] **P3** Dark mode
- [ ] **P3** Accessibility pass (keyboard navigation, alt text, contrast)
- [ ] **P3** Onboarding: ask for dietary preferences on first visit

---

## 7. Docs
- [x] Project layout + `./run.sh` quick start in README
- [ ] **P2** Architecture diagram (frontend → API → Postgres/Redis/LLM/YOLO)
- [ ] **P2** Screenshots / demo GIF in README
- [ ] **P3** `CONTRIBUTING.md` and an API usage example collection (e.g. `.http` or Postman file)
