from django.urls import path

from .web_views import (
    HomeView,
    LoginView,
    LogoutView,
    RecipeCatalogView,
    RecipeCreateView,
    RecipeDetailView,
    RecipeEditView,
    RecipeImportPageView,
    RegisterView,
    SelectionAddView,
    SelectionRemoveView,
    SelectionUpdateView,
    SelectionView,
)


urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("selection/", SelectionView.as_view(), name="selection"),
    path(
        "selection/add/<int:pk>/",
        SelectionAddView.as_view(),
        name="selection-add",
    ),
    path(
        "selection/remove/<int:pk>/",
        SelectionRemoveView.as_view(),
        name="selection-remove",
    ),
    path(
        "selection/update/<int:pk>/",
        SelectionUpdateView.as_view(),
        name="selection-update",
    ),
    path("recipes/", RecipeCatalogView.as_view(), name="recipe-catalog"),
    path("recipes/new/", RecipeCreateView.as_view(), name="recipe-create"),
    path(
        "recipes/import/",
        RecipeImportPageView.as_view(),
        name="recipe-import-page",
    ),
    path("recipes/<int:pk>/", RecipeDetailView.as_view(), name="recipe-page"),
    path(
        "recipes/<int:pk>/edit/",
        RecipeEditView.as_view(),
        name="recipe-edit",
    ),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
