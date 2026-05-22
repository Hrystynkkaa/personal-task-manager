import os
import csv
import json
from datetime import timedelta, datetime
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
import json
from datetime import timedelta
from .models import Task, TelegramUser
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from .models import Task, Routine
from django.contrib.auth import login, logout
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.utils.timezone import make_aware, localtime
from django.http import HttpResponse, JsonResponse, HttpResponseRedirect
from django.conf import settings
from django.db.models import Avg, Count
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Table, TableStyle, SimpleDocTemplate
from reportlab.lib import colors

from .models import Task, Category
from .forms import TaskForm, CategoryForm, RegisterForm, RoutineForm
import random
import string


@login_required
def get_telegram_code(request):
    tg_user, created = TelegramUser.objects.get_or_create(user=request.user)

    if not tg_user.auth_code:
        code = ''.join(random.choices(string.digits, k=6))
        tg_user.auth_code = code
        tg_user.save()

    return render(request, 'tasks/tg_connect.html', {'code': tg_user.auth_code})

@login_required
def export_tasks_pdf(request):
    category_id = request.GET.get('category')
    status_filter = request.GET.get('status')
    priority_filter = request.GET.get('priority')

    tasks = Task.objects.filter(user=request.user)
    now = timezone.now()

    if category_id and category_id != 'None':
        tasks = tasks.filter(category_id=category_id)

    if status_filter == 'overdue':
        tasks = tasks.filter(due_date__lt=now).exclude(status='completed')
    elif status_filter == 'pending':
        tasks = tasks.filter(status='pending', due_date__gte=now)
    elif status_filter == 'completed':
        tasks = tasks.filter(status='completed')

    if priority_filter and priority_filter != 'None':
        tasks = tasks.filter(priority=priority_filter)

        if priority_filter and priority_filter != 'None':
            tasks = tasks.filter(priority=priority_filter)

        date_from = request.GET.get('date_from')
        date_to = request.GET.get('date_to')

        if date_from and date_from != 'None':
            tasks = tasks.filter(due_date__date__gte=date_from)
        if date_to and date_to != 'None':
            tasks = tasks.filter(due_date__date__lte=date_to)

    total_count = tasks.count()
    completed_count = tasks.filter(status='completed').count()
    success_rate = round((completed_count / total_count * 100), 1) if total_count > 0 else 0

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="SmartTime_Report.pdf"'

    font_path = os.path.join(settings.BASE_DIR, 'tasks/templates/tasks/DejaVuSans.ttf')
    pdfmetrics.registerFont(TTFont('DejaVuSans', font_path))

    doc = SimpleDocTemplate(response, pagesize=A4, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
    elements = []

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('TitleStyle', fontName='DejaVuSans', fontSize=16, spaceAfter=10)
    info_style = ParagraphStyle('InfoStyle', fontName='DejaVuSans', fontSize=10, spaceAfter=20,
                                textColor=colors.HexColor("#555555"))

    elements.append(Paragraph(f"Звіт SmartTime для: {request.user.username}", title_style))
    elements.append(Paragraph(
        f"Всього завдань у вибірці: <b>{total_count}</b> | Виконано: <b>{completed_count}</b> ({success_rate}%) | Дата: <b>{timezone.now().strftime('%d.%m.%Y')}</b>",
        info_style))

    data = [['Назва', 'Категорія', 'Пріоритет', 'Статус', 'План', 'Факт', 'Дедлайн']]
    for task in tasks:
        status_text = "Виконано" if task.status == 'completed' else ("Прострочено" if task.is_overdue else "Очікує")
        cat_name = task.category.name[:15] if task.category else '-'
        priority_text = task.get_priority_display() if task.priority else '-'
        plan_str = str(task.planned_duration).split('.')[0] if task.planned_duration else '-'
        fact_str = str(task.actual_duration).split('.')[0] if task.actual_duration else '-'
        due_str = localtime(task.due_date).strftime("%d.%m %H:%M") if task.due_date else '-'

        title_text = (task.title[:25] + '..') if len(task.title) > 25 else task.title

        data.append([title_text, cat_name, priority_text, status_text, plan_str, fact_str, due_str])

    # Дизайн таблиці
    table = Table(data, colWidths=[120, 80, 60, 70, 50, 50, 70])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1a73e8")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, -1), 'DejaVuSans'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f9fa")]),
    ]))

    elements.append(table)
    doc.build(elements)

    return response


@login_required
def export_tasks_csv(request):
    category_id = request.GET.get('category')
    status_filter = request.GET.get('status')
    priority_filter = request.GET.get('priority')

    tasks = Task.objects.filter(user=request.user)
    now = timezone.now()

    if category_id and category_id != 'None':
        tasks = tasks.filter(category_id=category_id)

    if status_filter == 'overdue':
        tasks = tasks.filter(due_date__lt=now).exclude(status='completed')
    elif status_filter == 'pending':
        tasks = tasks.filter(status='pending', due_date__gte=now)
    elif status_filter == 'completed':
        tasks = tasks.filter(status='completed')

    if priority_filter and priority_filter != 'None':
        tasks = tasks.filter(priority=priority_filter)
        if priority_filter and priority_filter != 'None':
            tasks = tasks.filter(priority=priority_filter)

        date_from = request.GET.get('date_from')
        date_to = request.GET.get('date_to')

        if date_from and date_from != 'None':
            tasks = tasks.filter(due_date__date__gte=date_from)
        if date_to and date_to != 'None':
            tasks = tasks.filter(due_date__date__lte=date_to)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="SmartTime_Report.csv"'
    response.write('\ufeff')

    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Назва', 'Категорія', 'Пріоритет', 'Статус', 'План', 'Факт', 'Дедлайн'])

    for task in tasks:
        status_text = "Виконано" if task.status == 'completed' else ("Прострочено" if task.is_overdue else "Очікує")
        priority_text = task.get_priority_display() if task.priority else '-'
        plan_str = str(task.planned_duration).split('.')[0] if task.planned_duration else '-'
        fact_str = str(task.actual_duration).split('.')[0] if task.actual_duration else '-'
        due_str = localtime(task.due_date).strftime("%Y-%m-%d %H:%M") if task.due_date else '-'

        writer.writerow([
            task.title,
            task.category.name if task.category else 'Без категорії',
            priority_text,
            status_text,
            plan_str,
            fact_str,
            due_str
        ])
    return response


def get_task_history(user):
    history_data = Task.objects.filter(user=user, status='completed', actual_duration__isnull=False) \
        .values('title') \
        .annotate(
        avg_duration=Avg('actual_duration'),
        count=Count('id')
    )

    history = {}
    for item in history_data:
        duration = item['avg_duration']
        avg_seconds = int(duration.total_seconds()) if duration else 0

        hours = avg_seconds // 3600
        minutes = (avg_seconds % 3600) // 60
        formatted_time = f"{hours:02d}:{minutes:02d}"

        last_task = Task.objects.filter(
            user=user,
            title=item['title'],
            status='completed'
        ).order_by('-completed_at').first()

        history[item['title']] = {
            'duration': formatted_time,
            'avg_seconds': avg_seconds,

            'category': last_task.category_id if last_task else '',
            'priority': last_task.priority if last_task else '',

            'count': item['count']
        }
    return history

@login_required
def task_list(request):
    category_id = request.GET.get('category')
    status_filter = request.GET.get('status', 'pending')
    priority_filter = request.GET.get('priority')

    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')

    tasks = Task.objects.filter(user=request.user)
    now = timezone.now()

    if category_id:
        tasks = tasks.filter(category_id=category_id)

    if status_filter == 'overdue':
        tasks = tasks.filter(due_date__lt=now).exclude(status='completed')
    elif status_filter == 'pending':
        tasks = tasks.filter(status='pending', due_date__gte=now)
    elif status_filter == 'completed':
        tasks = tasks.filter(status='completed')
    elif status_filter == 'all':
        pass
    else:
        tasks = tasks.filter(status=status_filter)

    if priority_filter:
        tasks = tasks.filter(priority=priority_filter)

    if priority_filter:
        tasks = tasks.filter(priority=priority_filter)

        # ДОДАНО: Фільтруємо завдання за дедлайном
    if date_from:
        tasks = tasks.filter(due_date__date__gte=date_from)
    if date_to:
        tasks = tasks.filter(due_date__date__lte=date_to)

    categories = Category.objects.filter(user=request.user)
    routines = Routine.objects.filter(user=request.user)
    category_stats = []

    for category in categories:
        category_stats.append({
            'category': category,
            'total': Task.objects.filter(user=request.user, category=category).count(),
            'completed': Task.objects.filter(user=request.user, category=category, status='completed').count(),
            'overdue': Task.objects.filter(
                user=request.user,
                category=category,
                due_date__lt=now
            ).exclude(status='completed').count()
        })

    return render(request, 'tasks/task_list.html', {
        'tasks': tasks,
        'categories': categories,
        'category_stats': category_stats,
        'status_choices': Task.STATUS_CHOICES,
        'priority_choices': Task.PRIORITY_CHOICES,
        'selected_category': category_id,
        'selected_status': status_filter,
        'selected_priority': priority_filter,
        'routines': routines,
        'date_from': date_from,
        'date_to': date_to,
    })
@login_required
def task_create(request):
    task_history = get_task_history(request.user)

    if request.method == 'POST':
        if request.POST.get('is_routine') == 'on':
            title = request.POST.get('title')
            category_id = request.POST.get('category')
            start_date_str = request.POST.get('start_date')
            due_date_str = request.POST.get('due_date')
            selected_days = request.POST.getlist('routine_days')

            if start_date_str and due_date_str and selected_days:
                clean_start = start_date_str.replace('T', ' ')
                clean_due = due_date_str.replace('T', ' ')
                start_dt = datetime.strptime(clean_start, '%Y-%m-%d %H:%M')
                due_dt = datetime.strptime(clean_due, '%Y-%m-%d %H:%M')

                Routine.objects.create(
                    user=request.user,
                    title=title,
                    category_id=category_id if category_id else None,
                    start_time=start_dt.time(),
                    end_time=due_dt.time(),
                    start_date=start_dt.date(),
                    days_of_week=','.join(selected_days)
                )
                return redirect('calendar')

        data = request.POST.copy()

        duration = data.get('planned_duration')
        if duration and len(duration.split(':')) == 2:
            data['planned_duration'] = f"{duration}:00"

        if 'due_date' in data:
            data['due_date'] = data['due_date'].replace('T', ' ')

        form = TaskForm(data, user=request.user)

        if form.is_valid():
            task = form.save(commit=False)
            task.user = request.user

            new_cat_name = form.cleaned_data.get('new_category')
            if new_cat_name:
                category, _ = Category.objects.get_or_create(
                    user=request.user,
                    name=new_cat_name
                )
                task.category = category

            task.save()
            return redirect('task_list')
        else:
            print(form.errors)
    else:
        form = TaskForm(user=request.user)

    return render(request, 'tasks/task_form.html', {
        'form': form,
        'task_history': json.dumps(task_history)
    })


@login_required
def task_edit(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)
    task_history = get_task_history(request.user)

    if request.method == 'POST':
        data = request.POST.copy()

        duration = data.get('planned_duration')
        if duration and len(duration.split(':')) == 2:
            data['planned_duration'] = f"{duration}:00"

        for date_field in ['due_date', 'start_date']:
            if data.get(date_field):
                data[date_field] = data[date_field].replace('T', ' ')

        form = TaskForm(data, instance=task, user=request.user)
        if form.is_valid():
            form.save()
            return redirect('task_list')
        else:
            print(f"DEBUG: Помилки форми: {form.errors}")
    else:
        form = TaskForm(instance=task, user=request.user)


    formatted_due_date = ""
    if task.due_date:
        local_due = localtime(task.due_date)
        formatted_due_date = local_due.strftime('%Y-%m-%dT%H:%M')

    formatted_start_date = ""
    if hasattr(task, 'start_date') and task.start_date:
        local_start = localtime(task.start_date)
        formatted_start_date = local_start.strftime('%Y-%m-%dT%H:%M')

    duration_str = ""
    if task.planned_duration:
        total_seconds = int(task.planned_duration.total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        duration_str = f"{hours:02d}:{minutes:02d}"

    return render(request, 'tasks/task_form.html', {
        'form': form,
        'task_history': json.dumps(task_history),
        'formatted_due_date': formatted_due_date,
        'formatted_start_date': formatted_start_date,
        'duration_str': duration_str,
        'task': task
    })


# views.py
@login_required
def task_delete(request, pk):
    task = get_object_or_404(Task, id=pk, user=request.user)
    if request.method == 'POST' or request.method == 'GET':
        task.delete()

    return HttpResponseRedirect(request.META.get('HTTP_REFERER', '/'))

# views.py
@login_required
def bulk_delete(request):
    if request.method == 'POST':
        task_ids = request.POST.getlist('task_ids')
        Task.objects.filter(id__in=task_ids, user=request.user).delete()
    return HttpResponseRedirect(request.META.get('HTTP_REFERER', '/'))

@login_required
def category_list(request):
    return render(request, 'tasks/category_list.html', {'categories': Category.objects.filter(user=request.user)})


@login_required
def category_create(request):
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            category = form.save(commit=False)
            category.user = request.user
            category.save()
            if 'next' in request.GET:
                return redirect(request.GET.get('next'))
            return redirect('category_list')
    else:
        form = CategoryForm()
    return render(request, 'tasks/category_form.html', {'form': form})


@login_required
def task_complete(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)

    if request.method == 'POST':
        actual_time = request.POST.get('actual_duration')

        if actual_time == "unknown":
            avg_duration = Task.objects.filter(
                user=request.user,
                title=task.title,
                status='completed',
                actual_duration__isnull=False
            ).aggregate(Avg('actual_duration'))['actual_duration__avg']

            if avg_duration:
                task.actual_duration = avg_duration
            else:
                task.actual_duration = task.planned_duration
        else:
            task.actual_duration = actual_time

        task.status = 'completed'
        task.completed_at = timezone.now()
        task.save()


        next_url = request.GET.get('next') or request.POST.get('next')
        if next_url:
            return redirect(next_url)

        return redirect('task_list')

    return render(request, 'tasks/task_complete_confirm.html', {
        'task': task,
        'next': request.META.get('HTTP_REFERER')
    })
@login_required
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk, user=request.user)
    if request.method == 'POST':
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            return redirect('category_list')
    else:
        form = CategoryForm(instance=category)
    return render(request, 'tasks/category_form.html', {'form': form})


@login_required
def category_delete(request, pk):
    get_object_or_404(Category, pk=pk, user=request.user).delete()
    return redirect('category_list')


# --- Календар ---
@login_required
def calendar_view(request):
    return render(request, 'tasks/calendar.html')


@login_required
def calendar_events(request):
    start_str = request.GET.get('start')
    end_str = request.GET.get('end')

    if start_str and end_str:
        start_date = datetime.fromisoformat(start_str.split('T')[0]).date()
        end_date = datetime.fromisoformat(end_str.split('T')[0]).date()
    else:
        today = timezone.now().date()
        start_date = today - timedelta(days=30)
        end_date = today + timedelta(days=30)

    events = []
    now = timezone.now()

    tasks = Task.objects.filter(
        user=request.user,
        start_date__isnull=False,
        due_date__isnull=False
    ).exclude(status='cancelled')

    exception_map = {}

    for task in tasks:
        if getattr(task, 'routine_id', None) and getattr(task, 'original_routine_date', None):
            exception_map[(task.routine_id, task.original_routine_date)] = True

        if task.status == 'completed':
            color = '#34a853'
        elif task.due_date < now and task.status != 'completed':
            color = '#d93025'
        else:
            color = '#1a73e8'

        events.append({
            'id': f"task_{task.id}",
            'title': task.title,
            'start': localtime(task.start_date).isoformat(),
            'end': localtime(task.due_date).isoformat(),
            'allDay': False,
            'color': color,
            'url': f'/{task.id}/edit/',
            'extendedProps': {
                'description': task.description,
                'is_overdue': task.due_date < now and task.status != 'completed',
                'is_exception': getattr(task, 'is_exception', False)
            }
        })

    cancelled_tasks = Task.objects.filter(user=request.user, status='cancelled', routine__isnull=False)
    for c_task in cancelled_tasks:
        if getattr(c_task, 'original_routine_date', None):
            exception_map[(c_task.routine_id, c_task.original_routine_date)] = True

    routines = Routine.objects.filter(user=request.user)
    current_tz = timezone.get_current_timezone()

    for routine in routines:
        active_days = routine.active_days_list
        if not active_days:
            continue

        r_start = max(start_date, routine.start_date)
        r_end = min(end_date, routine.end_date) if routine.end_date else end_date

        current_date = r_start
        while current_date <= r_end:
            if current_date.weekday() in active_days:

                if (routine.id, current_date) not in exception_map:

                    ghost_start = datetime.combine(current_date, routine.start_time)
                    ghost_end = datetime.combine(current_date, routine.end_time)

                    ghost_start_aware = timezone.make_aware(ghost_start, current_tz)
                    ghost_end_aware = timezone.make_aware(ghost_end, current_tz)

                    if routine.end_time < routine.start_time:
                        ghost_end_aware += timedelta(days=1)

                    ghost_color = routine.category.color if routine.category and routine.category.color else '#808080'

                    events.append({
                        'id': f"routine_{routine.id}_{current_date.isoformat()}",
                        'title': f"🔄 {routine.title}",
                        'start': ghost_start_aware.isoformat(),
                        'end': ghost_end_aware.isoformat(),
                        'allDay': False,
                        'color': ghost_color,
                        'extendedProps': {
                            'is_routine': True,
                            'routine_id': routine.id,
                            'original_date': current_date.isoformat(),
                            'description': 'Повторювана подія'
                        }
                    })

            current_date += timedelta(days=1)

    return JsonResponse(events, safe=False)

@login_required
def category_events(request):
    categories = Category.objects.filter(user=request.user)
    events = []

    for cat in categories:
        if cat.start_time and cat.end_time:
            fc_days = [0, 1, 2, 3, 4, 5, 6]

            if hasattr(cat, 'days_of_week') and cat.days_of_week:
                fc_days = []
                for d in cat.days_of_week.split(','):
                    if d.strip().isdigit():
                        py_day = int(d.strip())
                        fc_day = (py_day + 1) % 7
                        fc_days.append(fc_day)

            events.append({
                'id': f"cat_{cat.id}",
                'title': cat.name,
                'startTime': cat.start_time.strftime('%H:%M:%S'),
                'endTime': cat.end_time.strftime('%H:%M:%S'),
                'daysOfWeek': fc_days,
                'color': cat.color if cat.color else '#cccccc',
                'display': 'background',
            })

    return JsonResponse(events, safe=False)

def register(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()

            login(request, user, backend='django.contrib.auth.backends.ModelBackend')

            return redirect('task_list')
    else:
        form = RegisterForm()
    return render(request, 'tasks/register.html', {'form': form})


@login_required
def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def find_free_slot(request):
    category_id = request.GET.get('category_id')
    duration_raw = request.GET.get('duration')

    user_start_str = request.GET.get('user_start')
    user_due_str = request.GET.get('user_due')
    task_id = request.GET.get('task_id', '0')

    if duration_raw and ':' in str(duration_raw):
        h, m = map(int, duration_raw.split(':'))
        duration_mins = h * 60 + m
    else:
        duration_mins = int(duration_raw or 60)

    from datetime import time

    if category_id and category_id != 'null' and category_id != '':
        category = get_object_or_404(Category, id=category_id, user=request.user)
        cat_start = category.start_time
        cat_end = category.end_time
        cat_days = category.days_of_week.split(',') if category.days_of_week else []
    else:
        category = None
        cat_start = time(0, 0)
        cat_end = time(23, 59)
        cat_days = ['0', '1', '2', '3', '4', '5', '6']

    if not cat_start or not cat_end:
        return JsonResponse({'slots': []})

    current_tz = timezone.get_current_timezone()

    # ЛОГІКА ПЕРЕВІРКИ КОНФЛІКТУ ВВЕДЕНОГО ЧАСУ
    conflict_task_title = None
    if user_start_str and user_due_str:
        try:
            clean_start_str = user_start_str.replace('T', ' ')
            clean_due_str = user_due_str.replace('T', ' ')
            u_start = timezone.make_aware(datetime.strptime(clean_start_str, '%Y-%m-%d %H:%M'), current_tz)
            u_due = timezone.make_aware(datetime.strptime(clean_due_str, '%Y-%m-%d %H:%M'), current_tz)

            intersecting_query = Task.objects.filter(
                user=request.user,
                status='pending',
                start_date__lt=u_due,
                due_date__gt=u_start
            )

            if task_id.isdigit() and int(task_id) > 0:
                intersecting_query = intersecting_query.exclude(pk=int(task_id))

            intersecting = intersecting_query.first()

            if intersecting:
                conflict_task_title = intersecting.title
            else:
                routines = Routine.objects.filter(user=request.user)
                for routine in routines:
                    if u_start.weekday() in routine.active_days_list:
                        is_excepted = Task.objects.filter(
                            user=request.user, routine=routine, original_routine_date=u_start.date(), status='cancelled'
                        ).exists()

                        if not is_excepted:
                            r_start = timezone.make_aware(datetime.combine(u_start.date(), routine.start_time), current_tz)
                            r_end = timezone.make_aware(datetime.combine(u_start.date(), routine.end_time), current_tz)
                            if routine.end_time < routine.start_time:
                                r_end += timedelta(days=1)

                            if u_start < r_end and u_due > r_start:
                                conflict_task_title = f"🔄 {routine.title}"
                                break

        except (ValueError, TypeError) as e:
            print(f"Помилка парсингу часу в find_free_slot: {e}")

    # ПОШУК ВІЛЬНИХ СЛОТІВ
    requested_duration = timedelta(minutes=duration_mins)
    now_local = timezone.localtime(timezone.now())
    slots = []

    for day_offset in range(7):
        current_day = (now_local + timedelta(days=day_offset)).date()

        if cat_days and str(current_day.weekday()) not in cat_days:
            continue

        start_work_naive = datetime.combine(current_day, cat_start)
        end_work_naive = datetime.combine(current_day, cat_end)
        if cat_end < cat_start:
            end_work_naive += timedelta(days=1)

        start_work = timezone.make_aware(start_work_naive, current_tz)
        end_work = timezone.make_aware(end_work_naive, current_tz)

        current_cursor = max(now_local, start_work) if day_offset == 0 else start_work

        day_tasks = Task.objects.filter(
            user=request.user,
            status='pending',
            start_date__lt=end_work,
            due_date__gt=start_work
        )

        if task_id.isdigit() and int(task_id) > 0:
            day_tasks = day_tasks.exclude(pk=int(task_id))

        combined_blocks = []

        for task in day_tasks:
            t_due = task.due_date.astimezone(current_tz)
            t_start = task.start_date.astimezone(current_tz) if task.start_date else t_due - (
                    task.planned_duration or timedelta(minutes=30))
            combined_blocks.append({'start': t_start, 'end': t_due})

        routines = Routine.objects.filter(user=request.user)
        for routine in routines:
            if current_day.weekday() in routine.active_days_list:
                has_exception = Task.objects.filter(
                    user=request.user, routine=routine, original_routine_date=current_day, status='cancelled'
                ).exists()

                if not has_exception:
                    r_start = timezone.make_aware(datetime.combine(current_day, routine.start_time), current_tz)
                    r_end = timezone.make_aware(datetime.combine(current_day, routine.end_time), current_tz)
                    if routine.end_time < routine.start_time:
                        r_end += timedelta(days=1)

                    if r_start < end_work and r_end > start_work:
                        combined_blocks.append({'start': r_start, 'end': r_end})

        combined_blocks.sort(key=lambda x: x['start'])

        for block in combined_blocks:
            t_start = block['start']
            t_due = block['end']

            if t_start >= current_cursor + requested_duration:
                slots.append({'start': current_cursor, 'end': current_cursor + requested_duration})
                if len(slots) >= 3: break

            current_cursor = max(current_cursor, t_due)

        if len(slots) < 3 and current_cursor + requested_duration <= end_work:
            slots.append({'start': current_cursor, 'end': current_cursor + requested_duration})

        if len(slots) >= 3: break

    results = [{
        'start_val': s['start'].strftime('%Y-%m-%dT%H:%M'),
        'due_val': s['end'].strftime('%Y-%m-%dT%H:%M'),
        'label': s['start'].strftime('%d.%m %H:%M')
    } for s in slots]

    return JsonResponse({
        'slots': results,
        'cat_start': cat_start.strftime('%H:%M'),
        'cat_end': cat_end.strftime('%H:%M'),
        'conflict_task': conflict_task_title
    })
@login_required
def check_conflicts(request):
    category_id = request.GET.get('category_id')
    planned_duration_str = request.GET.get('duration')
    due_date_str = request.GET.get('due_date')
    task_id = request.GET.get('task_id')

    if not (category_id and planned_duration_str and due_date_str):
        return JsonResponse({'status': 'incomplete'})

    try:
        print("\n--- СТАРТ ПЕРЕВІРКИ КОНФЛІКТІВ ---")
        category = get_object_or_404(Category, id=category_id, user=request.user)

        clean_due_date_str = due_date_str.replace('T', ' ')
        due_date_naive = datetime.strptime(clean_due_date_str, '%Y-%m-%d %H:%M')
        due_date = timezone.make_aware(due_date_naive)

        if ':' in planned_duration_str:
            h, m = map(int, planned_duration_str.split(':'))
            duration = timedelta(hours=h, minutes=m)
        else:
            duration = timedelta(minutes=int(planned_duration_str))

        start_time = due_date - duration
        now = timezone.now()
        recommendations = []

        current_tz = timezone.get_current_timezone()
        task_start = start_time.astimezone(current_tz)
        task_end = due_date.astimezone(current_tz)

        print(f"Завдання: {task_start.strftime('%d.%m %H:%M')} -> {task_end.strftime('%d.%m %H:%M')}")

        # Перевірка рамок категорії (Бронебійний метод)
        if category.start_time and category.end_time:

            task_weekday = str(task_start.weekday())
            if category.days_of_week and task_weekday not in category.days_of_week.split(','):
                recommendations.append(f"Категорія '{category.name}' не активна у цей день тижня.")
            cat_start = task_start.replace(hour=category.start_time.hour, minute=category.start_time.minute, second=0,
                                           microsecond=0)
            cat_end = task_start.replace(hour=category.end_time.hour, minute=category.end_time.minute, second=0,
                                         microsecond=0)

            # Якщо це нічна категорія
            if category.end_time < category.start_time:
                if task_start.time() < category.end_time:
                    cat_start -= timedelta(days=1)
                else:
                    cat_end += timedelta(days=1)

            print(
                f"Категорія '{category.name}' дозволяє: {cat_start.strftime('%d.%m %H:%M')} -> {cat_end.strftime('%d.%m %H:%M')}")

            # Сама перевірка
            if task_start < cat_start or task_end > cat_end:
                print(">>> ЗНАЙДЕНО ВИХІД ЗА РАМКИ КАТЕГОРІЇ!")
                recommendations.append(
                    f"Завдання виходить за межі часу категорії '{category.name}' "
                    f"({category.start_time.strftime('%H:%M')}-{category.end_time.strftime('%H:%M')})."
                )
            else:
                print(">>> Вписується в категорію.")

        # Перевірка накладання
        overlap_query = Task.objects.filter(
            user=request.user,
            due_date__gt=start_time,
            start_date__lt=due_date
        ).exclude(status='completed')

        if task_id and task_id.isdigit():
            overlap_query = overlap_query.exclude(id=int(task_id))

        overlapping_task = overlap_query.first()
        if overlapping_task:
            print(f">>> ЗНАЙДЕНО НАКЛАДАННЯ: {overlapping_task.title}")
            recommendations.append(f"Час збігається з іншим завданням: '{overlapping_task.title}'.")

        if start_time < now:
            diff = now - start_time
            mins = int(diff.total_seconds() // 60)
            if mins > 0:
                print(f">>> ЗНАЙДЕНО ЗАПІЗНЕННЯ: {mins} хв")
                recommendations.append(f"Ви запізнюєтесь на {mins} хв. Неможливо встигнути виконати до дедлайну.")

        print("--- КІНЕЦЬ ПЕРЕВІРКИ ---")
        return JsonResponse({
            'has_conflicts': len(recommendations) > 0,
            'recommendations': recommendations
        })

    except Exception as e:
        print(f"\n[КРИТИЧНА ПОМИЛКА В CHECK_CONFLICTS]: {e}\n")
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


from django.views.decorators.http import require_GET


@login_required
@require_GET
def cancel_routine_occurrence(request, routine_id):
    date_str = request.GET.get('date')

    # Шукаємо рутину
    routine = get_object_or_404(Routine, id=routine_id, user=request.user)

    if date_str:
        # Конвертуємо рядок з JS (YYYY-MM-DD) у дату
        original_date = datetime.strptime(date_str, '%Y-%m-%d').date()

        Task.objects.create(
            user=request.user,
            title=f"Скасовано: {routine.title}",
            status='cancelled',
            routine=routine,
            original_routine_date=original_date,
            is_exception=True
        )
        return JsonResponse({'status': 'ok'})

    return JsonResponse({'status': 'error', 'message': 'Date not provided'}, status=400)


@login_required
def routine_edit(request, pk):
    routine = get_object_or_404(Routine, pk=pk, user=request.user)

    if request.method == 'POST':
        data = request.POST.copy()

        selected_days = request.POST.getlist('routine_days')

        if selected_days:
            data['days_of_week'] = ','.join(selected_days)
        else:
            data['days_of_week'] = "0,1,2,3,4,5,6"

        form = RoutineForm(data, instance=routine, user=request.user)
        if form.is_valid():
            form.save()
            return redirect('task_list')
        else:
            print(f"Помилки: {form.errors}")
    else:
        form = RoutineForm(instance=routine, user=request.user)

    return render(request, 'tasks/routine_form.html', {'form': form, 'routine': routine})

@login_required
@require_GET
def edit_routine_occurrence(request, routine_id):
    """Створює реальне завдання на один день і повертає його ID для редагування"""
    date_str = request.GET.get('date')
    routine = get_object_or_404(Routine, id=routine_id, user=request.user)

    if date_str:
        original_date = datetime.strptime(date_str, '%Y-%m-%d').date()

        # Перевіряємо, чи немає вже винятку (щоб не створити дублікат)
        task = Task.objects.filter(routine=routine, original_routine_date=original_date).first()

        if not task:
            current_tz = timezone.get_current_timezone()
            start_dt = timezone.make_aware(datetime.combine(original_date, routine.start_time), current_tz)
            end_dt = timezone.make_aware(datetime.combine(original_date, routine.end_time), current_tz)

            if routine.end_time < routine.start_time:
                end_dt += timedelta(days=1)

            # Створюємо завдання-виняток
            task = Task.objects.create(
                user=request.user,
                title=routine.title,
                category=routine.category,
                start_date=start_dt,
                due_date=end_dt,
                planned_duration=end_dt - start_dt,
                routine=routine,
                original_routine_date=original_date,
                is_exception=True,
                status='pending'
            )

        return JsonResponse({'status': 'ok', 'task_id': task.id})
    return JsonResponse({'status': 'error'}, status=400)


@login_required
def routine_delete(request, pk):
    # Знаходимо рутину, перевіряючи, що вона належить саме цьому користувачу
    routine = get_object_or_404(Routine, pk=pk, user=request.user)

    # Видаляємо її з бази даних
    routine.delete()

    # Повертаємося на сторінку зі списком завдань
    return redirect('task_list')


@login_required
def analytics_dashboard(request):
    user_tasks = Task.objects.filter(user=request.user)
    completed_tasks = user_tasks.filter(status='completed').exclude(actual_duration__isnull=True)

    # 1. БАЗОВА СТАТИСТИКА
    planned_hours = sum([t.planned_duration.total_seconds() / 3600 for t in completed_tasks if t.planned_duration])
    actual_hours = sum([t.actual_duration.total_seconds() / 3600 for t in completed_tasks if t.actual_duration])

    # 2. ДИНАМІКА ЗА ОСТАННІ 7 ДНІВ (Для лінійного графіка)
    now = timezone.now()
    last_7_days = [(now - timedelta(days=i)).date() for i in range(6, -1, -1)]

    daily_labels = [day.strftime("%d.%m") for day in last_7_days]
    daily_actual = {day: 0 for day in last_7_days}
    daily_planned = {day: 0 for day in last_7_days}

    recent_tasks = completed_tasks.filter(completed_at__gte=now - timedelta(days=7))
    for task in recent_tasks:
        day = task.completed_at.date()
        if day in daily_actual:
            if task.actual_duration:
                daily_actual[day] += task.actual_duration.total_seconds() / 3600
            if task.planned_duration:
                daily_planned[day] += task.planned_duration.total_seconds() / 3600

    # 3. ТОЧНІСТЬ ПЛАНУВАННЯ ПО КАТЕГОРІЯХ (Для Радару)
    categories_data = {}
    for task in completed_tasks:
        cat_name = task.category.name if task.category else "Без категорії"
        if cat_name not in categories_data:
            categories_data[cat_name] = {'planned': 0, 'actual': 0}

        if task.planned_duration:
            categories_data[cat_name]['planned'] += task.planned_duration.total_seconds() / 3600
        if task.actual_duration:
            categories_data[cat_name]['actual'] += task.actual_duration.total_seconds() / 3600

    radar_labels = list(categories_data.keys())
    radar_planned = [round(data['planned'], 1) for data in categories_data.values()]
    radar_actual = [round(data['actual'], 1) for data in categories_data.values()]

    # 4. ТОП-5 Найдовші завдання
    top_tasks = sorted(completed_tasks, key=lambda t: t.actual_duration.total_seconds() if t.actual_duration else 0,
                       reverse=True)[:5]
    top_labels = [t.title[:20] + "..." if len(t.title) > 20 else t.title for t in top_tasks]
    top_times = [round(t.actual_duration.total_seconds() / 3600, 1) if t.actual_duration else 0 for t in top_tasks]

    context = {
        'total_completed': completed_tasks.count(),
        'planned_hours': round(planned_hours, 1),
        'actual_hours': round(actual_hours, 1),

        'daily_labels': json.dumps(daily_labels),
        'daily_actual': json.dumps([round(daily_actual[day], 1) for day in last_7_days]),
        'daily_planned': json.dumps([round(daily_planned[day], 1) for day in last_7_days]),

        'radar_labels': json.dumps(radar_labels),
        'radar_planned': json.dumps(radar_planned),
        'radar_actual': json.dumps(radar_actual),

        'top_labels': json.dumps(top_labels),
        'top_times': json.dumps(top_times),
    }

    return render(request, 'tasks/analytics.html', context)