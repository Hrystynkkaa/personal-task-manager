# tasks/urls.py
from django.urls import path
from . import views
from django.contrib.auth import views as auth_views
from .views import register

urlpatterns = [
    path('', views.task_list, name='task_list'),
    path('create/', views.task_create, name='task_create'),
    path('<int:pk>/edit/', views.task_edit, name='task_edit'),
    path('<int:pk>/delete/', views.task_delete, name='task_delete'),
    # Авторизація
    path('login/', auth_views.LoginView.as_view(template_name='tasks/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='/'), name='logout'),

    path('categories/', views.category_list, name='category_list'),
    path('categories/create/', views.category_create, name='category_create'),
    path('categories/edit/<int:pk>/', views.category_edit, name='category_edit'),
    path('categories/delete/<int:pk>/', views.category_delete, name='category_delete'),
    # Реєстрація
    path('register/', register, name='register'),
    path('export/csv/', views.export_tasks_csv, name='export_tasks_csv'),
    path('export/pdf/', views.export_tasks_pdf, name='export_tasks_pdf'),
    path('calendar/', views.calendar_view, name='calendar'),
    path('calendar/events/', views.calendar_events, name='calendar_events'),
    path('task/<int:pk>/complete/', views.task_complete, name='task_complete'),
    path('find-slot/', views.find_free_slot, name='find_free_slot'),
    path('bulk-delete/', views.bulk_delete, name='bulk_delete'),
    path('check-conflicts/', views.check_conflicts, name='check_conflicts'),
    path('calendar/category-events/', views.category_events, name='category_events'),
    path('routine/<int:routine_id>/cancel/', views.cancel_routine_occurrence, name='cancel_routine_occurrence'),
    path('routine/<int:pk>/edit/', views.routine_edit, name='routine_edit'),
    path('routine/<int:routine_id>/edit-occurrence/', views.edit_routine_occurrence, name='edit_routine_occurrence'),
    path('routine/<int:pk>/delete/', views.routine_delete, name='routine_delete'),
    path('analytics/', views.analytics_dashboard, name='analytics'),
    path('telegram-connect/', views.get_telegram_code, name='tg_connect'),
]

