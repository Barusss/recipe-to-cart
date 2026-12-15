from django.urls import path

from .web_views import (
    HomeView,
    LoginView,
    LogoutView,
    RecipeCatalogView,
    RecipeDetailView,
    RegisterView,
)


urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("recipes/", RecipeCatalogView.as_view(), name="recipe-catalog"),
    path("recipes/<int:pk>/", RecipeDetailView.as_view(), name="recipe-page"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
