export type GenerationRequest = {
  ingredients: string[]; cuisine?: string; dietary_preferences: string[]; allergies: string[]
  max_preparation_time?: number; max_cooking_time?: number; difficulty?: 'easy' | 'medium' | 'hard'
  servings: number; additional_instructions?: string
}
export type GeneratedIngredient = {
  name: string; normalized_name: string | null; ingredient_id: number | null
  quantity: number | null; unit: string | null; status: 'available' | 'missing' | 'unknown'; optional: boolean
  display_name?: string  // the name in the active language (set when the recipe was translated)
}
export type GeneratedRecipe = {
  generation_id: string; language?: string; recipe_name: string; description: string; cuisine: string | null
  meal_type: string | null; difficulty: string; servings: number; preparation_time: number
  cooking_time: number; total_time: number; ingredients: GeneratedIngredient[]
  instructions: { step: number; title: string; description: string; duration_minutes: number | null }[]
  dietary_tags: Record<string, boolean | null>; substitutions: string[]; cooking_tips: string[]
  retrieved_recipe_ids: string[]; generation_metadata: Record<string, unknown>
}
