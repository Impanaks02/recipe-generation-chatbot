from __future__ import annotations

import logging
import re
import time
import uuid
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.translation import translate_texts
from app.services.generated_translation import localized_recipe_data
from app.ai.generation.prompt_builder import SYSTEM_PROMPT, build_user_prompt
from app.ai.generation.recipe_validator import RecipeValidationError, validate_and_annotate
from app.ai.providers.base import (
    GenerationOutputError, ProviderError, log_original_exception,
    validation_error_category,
)
from app.ai.providers.provider_factory import get_recipe_provider
from app.ai.rag.retriever import retrieve_references
from app.core.config import settings
from app.models import GeneratedRecipe
from app.schemas.generation import GenerationRequest, GeneratedRecipeResponse, RecipeDraft
from app.services.ingredient_normalizer import IngredientNormalizer

logger = logging.getLogger(__name__)


class RecipeGenerationService:
    def __init__(self, db: Session, user_id: UUID | None = None):
        self.db = db
        self.user_id = user_id  # owner of any recipe this service saves (None = signed out)

    def preview(self, request: GenerationRequest) -> dict[str, object]:
        normalizer = IngredientNormalizer(self.db)
        norm = normalizer.normalize_many(request.ingredients)
        unresolved_allergies = [item.original_name for item in normalizer.normalize_many(request.allergies) if item.unresolved]
        unresolved_exclusions = [item.original_name for item in normalizer.normalize_many(request.excluded_ingredients) if item.unresolved]
        if unresolved_allergies:
            raise RecipeValidationError("An allergy could not be matched to the ingredient catalog; generation stopped for safety")
        if unresolved_exclusions:
            raise RecipeValidationError("An excluded ingredient could not be matched to the ingredient catalog")
        available = [{"input": item.original_name, "normalized_name": item.canonical_name,
                      "ingredient_id": item.ingredient_id, "resolved": not item.unresolved} for item in norm]
        refs = retrieve_references(self.db, request)
        return {"normalized_ingredients": available, "used_rag": bool(refs), "references": refs,
                "warning": None if refs else "No matching database references were retrieved; generation can proceed without RAG."}

    async def generate(self, request: GenerationRequest, previous: RecipeDraft | None = None, language: str = "en") -> GeneratedRecipeResponse:
        started = time.monotonic()
        request_id = uuid.uuid4()
        preview = self.preview(request)
        refs = preview["references"]
        provider = None
        try:
            provider = get_recipe_provider()
            prompt = build_user_prompt(request, preview["normalized_ingredients"], refs, previous)
            correction = ""
            deadline = time.monotonic() + settings.LLM_REQUEST_TIMEOUT_SECONDS
            for attempt in range(2):
                try:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise ProviderError("The configured recipe generation deadline elapsed")
                    result = await provider.generate(SYSTEM_PROMPT, prompt + correction, timeout_seconds=remaining)
                    draft, ingredients, dietary = validate_and_annotate(self.db, request, result.draft)
                    break
                except (ValidationError, RecipeValidationError) as exc:
                    category = validation_error_category(exc) if isinstance(exc, ValidationError) else "recipe_constraint_validation"
                    log_original_exception(logger, provider.provider_name, category, exc)
                    if attempt == 1:
                        public_message = {
                            "malformed_json": "The AI provider returned malformed structured output after a correction attempt.",
                            "recipe_schema_validation": "The AI provider response did not meet the required recipe schema after a correction attempt.",
                            "recipe_constraint_validation": "The AI provider could not produce a recipe that satisfies the validated recipe constraints.",
                        }.get(category, "The AI provider returned an invalid recipe response.")
                        raise GenerationOutputError(public_message, category) from exc
                    correction = "\nCorrect the previous output. Validation issue: " + str(exc)
        except ProviderError as exc:
            logger.error("Recipe generation failed request_id=%s provider=%s category=%s",
                         request_id, provider.provider_name if provider else settings.LLM_PROVIDER, exc.category)
            raise
        retrieved_ids = [UUID(str(ref["id"])) for ref in refs]
        generation_id = uuid.uuid4()
        metadata: dict[str, object] = {"provider": result.provider, "model": result.model, "used_rag": bool(refs),
                                      "request_id": str(request_id), "latency_ms": round((time.monotonic() - started) * 1000),
                                      "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
                                      "warning": preview["warning"]}
        response_data = {"generation_id": str(generation_id), **draft.model_dump(mode="json"), "ingredients": ingredients,
                         "dietary_tags": dietary, "retrieved_recipe_ids": [str(value) for value in retrieved_ids],
                         "generation_metadata": metadata}
        record = GeneratedRecipe(id=generation_id, user_id=self.user_id, request_data=request.model_dump(mode="json"), recipe_data=response_data,
                                 provider=result.provider, model=result.model,
                                 retrieved_recipe_ids=[str(value) for value in retrieved_ids], validation_status="validated")
        self.db.add(record)
        self.db.commit()
        logger.info("Recipe generated request_id=%s provider=%s model=%s latency_ms=%s used_rag=%s",
                    request_id, result.provider, result.model, metadata["latency_ms"], bool(refs))
        return await self._localized_response(record, response_data, language)

    async def _localized_response(self, record: GeneratedRecipe, response_data: dict, language: str) -> GeneratedRecipeResponse:
        """Show the validated English recipe in ``language``; if translating fails, fall back to English with a warning."""
        if language != "en":
            try:
                return GeneratedRecipeResponse.model_validate(await localized_recipe_data(self.db, record, language))
            except ProviderError as exc:
                logger.warning("Recipe %s was generated but could not be translated to %s: %s", record.id, language, exc)
                response_data = {**response_data, "generation_metadata": {**response_data["generation_metadata"], "translation_warning": str(exc)}}
        return GeneratedRecipeResponse.model_validate(response_data)

    async def refine(self, generation_id: UUID, instructions: str, language: str = "en") -> GeneratedRecipeResponse:
        record = self.db.get(GeneratedRecipe, generation_id)
        # Someone else's saved recipe is reported as missing, never as forbidden.
        if record is None or (record.user_id is not None and record.user_id != self.user_id):
            raise LookupError("Generated recipe not found")
        request = GenerationRequest.model_validate(record.request_data)
        prior = RecipeDraft.model_validate({key: value for key, value in record.recipe_data.items()
            if key in RecipeDraft.model_fields})
        text = instructions.strip()
        if language != "en":
            # The restriction parsing below (exclusions, diets, servings) understands English only, so check it on the English meaning.
            text = (await translate_texts([text], "en"))[0]
        for match in re.finditer(r"\b(?:remove|omit|exclude|without)\s+([a-z][a-z\s-]{1,60}?)(?=\s+(?:from|and|but|while|to|for)|[,.!?]|$)", text, re.IGNORECASE):
            excluded_name = match.group(1).strip()
            if excluded_name and excluded_name.casefold() not in {name.casefold() for name in request.excluded_ingredients}:
                request.excluded_ingredients.append(excluded_name)
        # Follow-up restrictions strengthen the saved request; they never remove a prior restriction.
        restriction_patterns = {
            "vegan": r"\bvegan\b", "vegetarian": r"\bvegetarian\b", "gluten_free": r"gluten[ -]free",
            "dairy_free": r"dairy[ -]free", "egg_free": r"egg[ -]free",
        }
        for tag, pattern in restriction_patterns.items():
            if re.search(pattern, text, re.IGNORECASE) and tag not in request.dietary_preferences:
                request.dietary_preferences.append(tag)
        serving_match = re.search(r"(?:serves?|servings? to|for)\s+(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b", text, re.IGNORECASE)
        if serving_match:
            number_words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
            requested_servings = number_words.get(serving_match.group(1).lower(), int(serving_match.group(1)) if serving_match.group(1).isdigit() else 0)
            if 1 <= requested_servings <= 20:
                request.servings = requested_servings
        prep_match = re.search(r"(?:prep(?:aration)? time|prep)\s+(?:to|under|within)\s+(\d{1,4})\s*(?:minutes?|mins?)\b", text, re.IGNORECASE)
        if prep_match:
            requested_max = int(prep_match.group(1))
            request.max_preparation_time = min(request.max_preparation_time, requested_max) if request.max_preparation_time else requested_max
        request.additional_instructions = ((request.additional_instructions + "\n") if request.additional_instructions else "") + "Refinement: " + text
        # Generation uses the original saved constraints and creates a new immutable history record.
        return await self.generate(request, previous=prior, language=language)
