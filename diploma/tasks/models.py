from django.db import models
from django.contrib.auth.models import User
from django.db.models import Avg, Count
from django.utils import timezone
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.db import models
from django.contrib.auth.models import User


class TelegramUser(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='telegram_profile')
    chat_id = models.BigIntegerField(unique=True, null=True, blank=True)
    auth_code = models.CharField(max_length=10, unique=True, null=True, blank=True)
    notifications_enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"TG: {self.user.username}"

class Category(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    color = models.CharField(max_length=20, null=True, blank=True)
    start_time = models.TimeField(null=True, blank=True, help_text="Час початку категорії (наприклад 09:00)")
    end_time = models.TimeField(null=True, blank=True, help_text="Час кінця категорії (наприклад 18:00)")

    days_of_week = models.CharField(max_length=20, default='0,1,2,3,4,5,6')

    @property
    def active_days_list(self):
        if not self.days_of_week:
            return []
        return [int(day) for day in self.days_of_week.split(',') if day.strip().isdigit()]

    def __str__(self):
        return self.name

    class Meta:
        db_table = 'categories'

class Routine(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=255)

    # Часові рамки самої події
    start_time = models.TimeField()
    end_time = models.TimeField()

    # Дні тижня, коли це повторюється
    days_of_week = models.CharField(max_length=20)

    # Період дії рутини
    start_date = models.DateField(default=timezone.now)  # Відколи правило починає діяти
    end_date = models.DateField(null=True, blank=True)  # Якщо це тимчасова рутина

    def __str__(self):
        return f"Рутина: {self.title} ({self.days_of_week})"

    @property
    def active_days_list(self):
        if not self.days_of_week:
            return []
        return [int(day) for day in self.days_of_week.split(',') if day.strip().isdigit()]

    class Meta:
        db_table = 'routines'

# models.py
class Task(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Очікує'),
        ('completed', 'Виконано'),
        ('cancelled', 'Скасовано'),
    ]
    PRIORITY_CHOICES = (
        ('high', '🔴 Високий'),
        ('medium', '🟡 Середній'),
        ('low', '🟢 Низький'),
    )
    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default='medium',
        verbose_name="Пріоритет"
    )

    @property
    def is_overdue(self):
        if self.status != 'completed' and self.due_date:
            return timezone.now() > self.due_date
        return False

    def get_probability(self):
        """Розрахунок ймовірності успіху на основі минулого досвіду"""
        if not self.planned_duration:
            return None

        # Шукаємо середній час виконання схожих завдань
        avg_seconds = Task.objects.filter(
            user=self.user,
            title__iexact=self.title,
            status='completed',
            actual_duration__isnull=False
        ).aggregate(Avg('actual_duration'))['actual_duration__avg']

        if not avg_seconds:
            return 100

        avg_t = avg_seconds.total_seconds()
        plan_t = self.planned_duration.total_seconds()

        # Формула: Плановано / Середнє * 100
        probability = int((plan_t / avg_t) * 100)
        return min(probability, 100)

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=255)
    description = models.TextField(null=True, blank=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, null=True, blank=True)
    start_date = models.DateTimeField(null=True, blank=True)
    due_date = models.DateTimeField(null=True, blank=True)
    planned_duration = models.DurationField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    actual_duration = models.DurationField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    routine = models.ForeignKey('Routine', on_delete=models.CASCADE, null=True, blank=True, related_name='exceptions')
    is_exception = models.BooleanField(default=False)
    original_routine_date = models.DateField(null=True, blank=True)
    notification_sent = models.BooleanField(default=False)
    def __str__(self):
        return self.title

    class Meta:
        db_table = 'tasks'

class TaskStatistics(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    total_tasks = models.IntegerField(null=True, blank=True)
    completed_tasks = models.IntegerField(null=True, blank=True)
    overdue_tasks = models.IntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'task_statistics'


