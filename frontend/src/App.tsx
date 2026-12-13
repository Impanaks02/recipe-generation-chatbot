import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import HomePage from './pages/HomePage'
import RecipeRecommendations from './pages/RecipeRecommendations'
import RecipeDetails from './pages/RecipeDetails'
import AuthPage from './pages/AuthPage'
import ChatPage from './pages/ChatPage'
import FavoritesPage from './pages/FavoritesPage'
import ProfilePage from './pages/ProfilePage'
import PantryPage from './pages/PantryPage'
import HistoryPage from './pages/HistoryPage'
import HistoryDetailPage from './pages/HistoryDetailPage'
import NavBar from './components/NavBar'

export default function App() {
  return (
    <Routes>
      <Route element={<><NavBar /><Outlet /></>}>
        <Route path="/" element={<HomePage />} />
        <Route path="/recipes" element={<RecipeRecommendations />} />
        <Route path="/recipes/:recipeId" element={<RecipeDetails />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/pantry" element={<PantryPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/history/:id" element={<HistoryDetailPage />} />
        <Route path="/favorites" element={<FavoritesPage />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/signup" element={<AuthPage mode="signup" />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
