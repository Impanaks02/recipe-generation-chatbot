import { api } from './api'

export type Ingredient = { id: number; canonical_name: string; category: string; is_allergen: boolean; translations?: Record<string, string> }
export type Prediction = {
  original_name: string; canonical_name: string | null; ingredient_id: number | null
  confidence: number | null; unresolved: boolean; source: string; count?: number
}
export type Detection = {
  detection_id: string; image_id: string; status: string; ingredients: Prediction[]; warnings: string[]
}
export type UploadedImage = { image_id: string; filename: string; status: string }

export async function listIngredients(): Promise<Ingredient[]> {
  return (await api.get<Ingredient[]>('/api/ingredients', { params: { limit: 500 } })).data
}
export async function uploadImage(file: File, onProgress: (percent: number) => void): Promise<UploadedImage> {
  const body = new FormData(); body.append('file', file)
  return (await api.post<UploadedImage>('/api/images/upload', body, {
    onUploadProgress: (event) => onProgress(event.total ? Math.round(event.loaded * 100 / event.total) : 0),
  })).data
}
export async function detectIngredients(imageId: string): Promise<Detection> {
  return (await api.post<Detection>('/api/ingredients/detect/hybrid', { image_id: imageId })).data
}
export async function confirmIngredients(detectionId: string, ingredientIds: number[]) {
  return (await api.post('/api/ingredients/confirm', { detection_id: detectionId, ingredient_ids: ingredientIds })).data
}
