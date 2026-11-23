import { Navigate, Route, Routes } from 'react-router-dom'
import HomePage from './pages/HomePage'
import RecipeRecommendations from './pages/RecipeRecommendations'
import RecipeDetails from './pages/RecipeDetails'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/recipes" element={<RecipeRecommendations />} />
      <Route path="/recipes/:recipeId" element={<RecipeDetails />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
