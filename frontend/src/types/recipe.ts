export type RecipeSummary = {
  id: string; name: string; description: string | null; cuisine: string | null; meal_type: string | null
  cooking_time: number | null; preparation_time: number | null; difficulty: string | null; servings: number | null
  dietary_tags: Record<string, boolean | null>; image_url: string | null; source: string | null; source_url: string | null
}
export type RecipeIngredient = { ingredient_id: number; ingredient_name: string; quantity: number | null; unit: string | null; is_optional: boolean; preparation_note: string | null }
export type RecipeDetail = RecipeSummary & { ingredients: RecipeIngredient[]; steps: { step_number: number; instruction: string; duration_minutes: number | null }[]; unmatched_ingredients: { id: number; original_description: string; parsed_name: string; is_optional: boolean; review_status: string }[] }
export type Recommendation = {
  recipe_id: string; recipe_name: string; ingredient_coverage: number; total_required_ingredients: number; matched_ingredients: string[]
  missing_ingredients: string[]; optional_missing_ingredients: string[]; ranking_score: number
  semantic_similarity: number | null; recommendation_reason: string; ranking_explanation: string; preparation_time: number | null
  cuisine: string | null; image_url: string | null; dietary_tags: Record<string, boolean | null>
}
export type RecommendationResponse = { recommendations: Recommendation[]; semantic_available: boolean; warnings: string[] }
export type RecipeFilters = { dietary_preferences: string[]; cuisine_preference: string; meal_type_preference: string; max_preparation_time: string }
