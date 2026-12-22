from django.urls import path

from .web_views import (
    HomeView,
    LoginView,
    LogoutView,
    RecipeCatalogView,
    RecipeCreateView,
    RecipeDeleteView,
    RecipeDetailView,
    RecipeEditView,
    RecipeImportPageView,
    RegisterView,
    SelectionAddView,
    SelectionRemoveView,
    SelectionUpdateView,
    SelectionView,
    ShoppingListCreatePageView,
    ShoppingListDeletePageView,
    ShoppingListDetailPageView,
    ShoppingListItemTogglePageView,
    ShoppingListsPageView,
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
    path(
        "shopping-lists/",
        ShoppingListsPageView.as_view(),
        name="shopping-lists-page",
    ),
    path(
        "shopping-lists/create/",
        ShoppingListCreatePageView.as_view(),
        name="shopping-list-create-page",
    ),
    path(
        "shopping-lists/<int:pk>/",
        ShoppingListDetailPageView.as_view(),
        name="shopping-list-page",
    ),
    path(
        "shopping-lists/<int:pk>/delete/",
        ShoppingListDeletePageView.as_view(),
        name="shopping-list-delete-page",
    ),
    path(
        "shopping-lists/<int:list_pk>/items/<int:item_pk>/toggle/",
        ShoppingListItemTogglePageView.as_view(),
        name="shopping-list-item-toggle-page",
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
    path(
        "recipes/<int:pk>/delete/",
        RecipeDeleteView.as_view(),
        name="recipe-delete",
    ),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
