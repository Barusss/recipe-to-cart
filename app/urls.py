from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CSRFCookieView,
    CurrentUserView,
    LoginView,
    LogoutView,
    RecipeImportView,
    RecipeSourceSearchView,
    RecipeViewSet,
    RegisterView,
    ShoppingListDetailView,
    ShoppingListItemView,
    ShoppingListView,
)


router = DefaultRouter()
router.register("recipes", RecipeViewSet, basename="recipe")

urlpatterns = [
    path("auth/csrf/", CSRFCookieView.as_view(), name="api-csrf"),
    path("auth/register/", RegisterView.as_view(), name="api-register"),
    path("auth/login/", LoginView.as_view(), name="api-login"),
    path("auth/logout/", LogoutView.as_view(), name="api-logout"),
    path("auth/me/", CurrentUserView.as_view(), name="api-me"),
    path("recipes/sources/search/", RecipeSourceSearchView.as_view(), name="recipe-source-search"),
    path("recipes/import/", RecipeImportView.as_view(), name="recipe-import"),
    path("", include(router.urls)),
    path("shopping-lists/", ShoppingListView.as_view(), name="shopping-list-list"),
    path(
        "shopping-lists/<int:pk>/",
        ShoppingListDetailView.as_view(),
        name="shopping-list-detail",
    ),
    path(
        "shopping-lists/<int:list_pk>/items/<int:item_pk>/",
        ShoppingListItemView.as_view(),
        name="shopping-list-item",
    ),
]
