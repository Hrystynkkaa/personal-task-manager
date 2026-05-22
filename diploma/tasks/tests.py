from django.test import TestCase
from django.utils import timezone
from django.contrib.auth.models import User
from .models import Task, Category, Routine
from datetime import timedelta, time

class AdvancedTaskLogicTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='testuser', password='password123')
        self.category = Category.objects.create(
            user=self.user, name="Робота", color="#00FF00"
        )
        self.base_time = timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)

    def test_probability_calculation(self):
        """
        Сценарій 1: Перевірка алгоритму предиктивної оцінки (get_probability).
        Перевіряє, чи правильно система вираховує відсоток успіху на основі минулого досвіду.
        """
        # 1. Створюємо виконане завдання
        Task.objects.create(
            user=self.user,
            title="Аналіз даних",
            status='completed',
            planned_duration=timedelta(hours=1),
            actual_duration=timedelta(hours=2)
        )

        # 2. Створюємо нове завдання з такою ж назвою
        new_task = Task.objects.create(
            user=self.user,
            title="Аналіз даних",
            planned_duration=timedelta(hours=1),
            status='pending'
        )

        self.assertEqual(new_task.get_probability(), 50)

    def test_routine_exception_map(self):
        """
        Сценарій 2: Перевірка логіки "рутин-привидів" та створення винятку.
        """
        routine = Routine.objects.create(
            user=self.user,
            title="Ранкове читання",
            start_time=time(8, 0),
            end_time=time(9, 0),
            days_of_week="0,1,2,3,4,5,6"
        )

        exception_task = Task.objects.create(
            user=self.user,
            title=routine.title,
            routine=routine,
            is_exception=True,
            due_date=self.base_time
        )

        self.assertTrue(exception_task.is_exception)
        exceptions_count = Task.objects.filter(user=self.user, is_exception=True).count()
        self.assertEqual(exceptions_count, 1)