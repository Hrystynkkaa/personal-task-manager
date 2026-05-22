from django.contrib import admin
from .models import Task, Category, Routine, TaskStatistics

@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'status', 'due_date', 'priority')
    list_filter = ('status', 'priority', 'category')
    search_fields = ('title',)

admin.site.register(Category)
admin.site.register(Routine)
admin.site.register(TaskStatistics)
