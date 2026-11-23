"""Central model registry imported by Alembic and test fixtures."""
from app.models.chat import ChatMessage, ChatSession
from app.models.favorite import Favorite
from app.models.ingredient import Ingredient, IngredientAlias
from app.models.image import UploadedImage
from app.models.recipe import DatasetIngestionRun, GeneratedRecipe, Recipe, RecipeEmbedding, RecipeIngredient, RecipeStep, UnmatchedRecipeIngredient
from app.models.substitution import Substitution
from app.models.user import IngredientDetection, User, UserIngredient, UserPreference

__all__ = [
    "ChatMessage", "ChatSession", "Favorite", "Ingredient", "IngredientAlias",
    "IngredientDetection", "Recipe", "RecipeEmbedding", "RecipeIngredient", "UnmatchedRecipeIngredient", "DatasetIngestionRun", "GeneratedRecipe",
    "RecipeStep", "Substitution", "UploadedImage", "User", "UserIngredient", "UserPreference",
]
