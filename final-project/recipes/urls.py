"""URL configuration for the recipes app.

HTML routes sit at the top level; every JSON endpoint is namespaced under
``/api/`` so it is obvious in a URL whether a request is a page or a fetch.
"""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = 'recipes'

urlpatterns = [
    # Public / auth -------------------------------------------------------- #
    path('', views.landing, name='landing'),
    path('register/', views.register, name='register'),
    path(
        'login/',
        auth_views.LoginView.as_view(template_name='recipes/login.html'),
        name='login',
    ),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),

    # Pages ---------------------------------------------------------------- #
    path('dashboard/', views.dashboard, name='dashboard'),
    path('recipes/', views.recipe_list, name='recipe_list'),
    path('recipes/new/', views.recipe_create, name='recipe_create'),
    path('recipes/<int:pk>/', views.recipe_detail, name='recipe_detail'),
    path('recipes/<int:pk>/edit/', views.recipe_edit, name='recipe_edit'),
    path('recipes/<int:pk>/delete/', views.recipe_delete, name='recipe_delete'),
    path('planner/', views.planner, name='planner'),
    path('shopping/', views.shopping_list, name='shopping_list'),

    # JSON API ------------------------------------------------------------- #
    path('api/recipes/search/', views.api_recipe_search, name='api_recipe_search'),
    path(
        'api/recipes/<int:pk>/favourite/',
        views.api_recipe_favourite,
        name='api_recipe_favourite',
    ),
    path('api/plan/', views.api_plan_entry, name='api_plan_entry'),
    path('api/plan/<int:pk>/move/', views.api_plan_move, name='api_plan_move'),
    path('api/plan/<int:pk>/', views.api_plan_delete, name='api_plan_delete'),
    path('api/shopping/', views.api_shopping_list, name='api_shopping_list'),
    path('api/shopping/add/', views.api_shopping_add, name='api_shopping_add'),
    path(
        'api/shopping/<int:pk>/toggle/',
        views.api_shopping_toggle,
        name='api_shopping_toggle',
    ),
]
