from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User
from datetime import time
from .models import Routine # Переконайся, що імпортуєш свою модель Routine

@receiver(post_save, sender=User)
def create_default_sleep_routine(sender, instance, created, **kwargs):
    if created:
        Routine.objects.create(
            user=instance,
            title="Сон 💤",
            start_time=time(23, 0),
            end_time=time(8, 0),
            days_of_week="0,1,2,3,4,5,6"
        )