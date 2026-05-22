from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Task, Category

from .models import Routine

DAYS_CHOICES = [
    ('0', 'Понеділок'), ('1', 'Вівторок'), ('2', 'Середа'),
    ('3', 'Четвер'), ('4', 'П\'ятниця'), ('5', 'Субота'), ('6', 'Неділя')
]

class RoutineForm(forms.ModelForm):
    days = forms.MultipleChoiceField(
        choices=DAYS_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'days-checkboxes'}),
        label="Дні повторення",
        required=True
    )
    start_time = forms.TimeField(required=True, widget=forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control'}), label="Час початку")
    end_time = forms.TimeField(required=True, widget=forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'form-control'}), label="Час кінця")

    class Meta:
        model = Routine
        fields = ['title', 'category', 'start_time', 'end_time']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields['category'].queryset = Category.objects.filter(user=user)
        if self.instance and self.instance.pk and self.instance.days_of_week:
            self.initial['days'] = self.instance.days_of_week.split(',')

    def save(self, commit=True):
        routine = super().save(commit=False)
        routine.days_of_week = ','.join(self.cleaned_data.get('days', []))
        if commit:
            routine.save()
        return routine

class CategoryForm(forms.ModelForm):
    # Створюємо віртуальне поле з чекбоксами
    days = forms.MultipleChoiceField(
        choices=DAYS_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'days-checkboxes'}),
        label="Активні дні тижня",
        required=True
    )

    start_time = forms.TimeField(required=True, widget=forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}))
    end_time = forms.TimeField(required=True, widget=forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}))

    class Meta:
        model = Category
        fields = ['name', 'color', 'start_time', 'end_time']
        widgets = {
            'color': forms.TextInput(
                attrs={'type': 'color', 'class': 'form-control', 'style': 'height: 40px; width: 60px; padding: 0;'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.days_of_week:
            self.initial['days'] = self.instance.days_of_week.split(',')
        elif not self.instance.pk:
            self.initial['days'] = ['0', '1', '2', '3', '4', '5', '6']

    def save(self, commit=True):
        category = super().save(commit=False)
        category.days_of_week = ','.join(self.cleaned_data.get('days', []))
        if commit:
            category.save()
        return category


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'description', 'priority', 'category', 'start_date', 'due_date', 'planned_duration']

        labels = {
            'title': 'Назва завдання',
            'description': 'Опис',
            'priority': 'Пріоритет',
            'category': 'Категорія',
            'start_date': 'Час початку',
            'due_date': 'Крайній термін (Дедлайн)',
            'planned_duration': 'Запланована тривалість (год:хв)',
        }

        widgets = {
            'start_date': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local', 'class': 'form-control'}
            ),
            # Віджет для дедлайну
            'due_date': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local', 'class': 'form-control'}
            ),
            'description': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'priority': forms.Select(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-control'}),
            'planned_duration': forms.TextInput(attrs={
                'type': 'time',
                'class': 'form-control',
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if user:
            self.fields['category'].queryset = Category.objects.filter(user=user)

        # Коректне відображення дат при редагуванні існуючого завдання
        if self.instance.pk:
            if self.instance.start_date:
                self.initial['start_date'] = self.instance.start_date.strftime('%Y-%m-%dT%H:%M')
            if self.instance.due_date:
                self.initial['due_date'] = self.instance.due_date.strftime('%Y-%m-%dT%H:%M')

        self.fields['category'].empty_label = "Оберіть категорію"

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        due_date = cleaned_data.get("due_date")

        # Перевіряємо, чи є обидві дати, і порівнюємо їх
        if start_date and due_date:
            if due_date < start_date:
                # Видаємо красиву помилку прив'язану до поля дедлайну
                self.add_error('due_date', "Дедлайн не може бути раніше за час початку виконання!")

        return cleaned_data
class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ['username', 'email']