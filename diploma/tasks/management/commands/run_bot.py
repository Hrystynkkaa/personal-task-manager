import os
import re
import telebot
from telebot import types
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.conf import settings
from tasks.models import TelegramUser, Task, Category, Routine
from apscheduler.schedulers.background import BackgroundScheduler
from django_apscheduler.jobstores import DjangoJobStore
from datetime import timedelta, datetime, time
import logging

TOKEN = settings.TELEGRAM_BOT_TOKEN
bot = telebot.TeleBot(TOKEN)
logger = logging.getLogger(__name__)


def parse_time_input(text):
    text = text.lower().strip()
    if ':' in text:
        parts = text.split(':')
        return int(parts[0]) * 60 + int(parts[1])
    hours, minutes = 0, 0
    h_match = re.search(r'(\d+)\s*(г|год|h)', text)
    if h_match: hours = int(h_match.group(1))
    m_match = re.search(r'(\d+)\s*(х|хв|m)', text)
    if m_match: minutes = int(m_match.group(1))
    if h_match or m_match: return hours * 60 + minutes
    match = re.search(r'\d+', text)
    if match: return int(match.group())
    raise ValueError("Не знайдено чисел")


def validate_task_time(task, new_start_dt):
    warnings = []
    duration = task.planned_duration if hasattr(task, 'planned_duration') and task.planned_duration else timedelta(
        minutes=60)
    new_due_dt = new_start_dt + duration
    now = timezone.now()

    if new_start_dt < now:
        diff_mins = int((now - new_start_dt).total_seconds() // 60)
        if diff_mins > 0:
            warnings.append(f"Час у минулому (запізнення на {diff_mins} хв).")

    if hasattr(task, 'category') and task.category:
        cat = task.category
        task_weekday = str(new_start_dt.weekday())

        if cat.days_of_week and task_weekday not in cat.days_of_week.split(','):
            warnings.append(f"Категорія '{cat.name}' не активна у цей день.")

        if cat.start_time and cat.end_time:
            cat_start = new_start_dt.replace(hour=cat.start_time.hour, minute=cat.start_time.minute, second=0,
                                             microsecond=0)
            cat_end = new_start_dt.replace(hour=cat.end_time.hour, minute=cat.end_time.minute, second=0, microsecond=0)

            if cat.end_time < cat.start_time:
                if new_start_dt.time() < cat.end_time:
                    cat_start -= timedelta(days=1)
                else:
                    cat_end += timedelta(days=1)

            if new_start_dt < cat_start or new_due_dt > cat_end:
                warnings.append(
                    f"Виходить за рамки категорії '{cat.name}' ({cat.start_time.strftime('%H:%M')}-{cat.end_time.strftime('%H:%M')}).")

    overlap_query = Task.objects.filter(user=task.user, start_date__lt=new_due_dt).exclude(status='completed').exclude(
        id=task.id)
    if hasattr(Task, 'due_date'):
        overlap_query = overlap_query.filter(due_date__gt=new_start_dt)
    else:
        overlap_query = overlap_query.filter(start_date__gt=new_start_dt - duration)

    for other in overlap_query:
        warnings.append(f"Накладається на завдання: '{other.title}'.")

    return warnings


def get_suggested_slots(task, count=2):
    duration = task.planned_duration if hasattr(task, 'planned_duration') and task.planned_duration else timedelta(
        minutes=60)
    now_local = timezone.localtime(timezone.now())

    discard_mins = now_local.minute % 15
    if discard_mins != 0:
        now_local += timedelta(minutes=(15 - discard_mins))
    now_local = now_local.replace(second=0, microsecond=0)

    current_tz = timezone.get_current_timezone()
    slots = []

    if hasattr(task, 'category') and task.category:
        cat = task.category
        cat_start = cat.start_time or time(0, 0)
        cat_end = cat.end_time or time(23, 59)
        cat_days = cat.days_of_week.split(',') if cat.days_of_week else [str(i) for i in range(7)]
    else:
        cat_start, cat_end = time(0, 0), time(23, 59)
        cat_days = [str(i) for i in range(7)]

    for day_offset in range(7):
        if len(slots) >= count: break
        current_day = (now_local + timedelta(days=day_offset)).date()

        if str(current_day.weekday()) not in cat_days: continue

        start_work_naive = datetime.combine(current_day, cat_start)
        end_work_naive = datetime.combine(current_day, cat_end)
        if cat_end < cat_start: end_work_naive += timedelta(days=1)

        start_work = timezone.make_aware(start_work_naive, current_tz)
        end_work = timezone.make_aware(end_work_naive, current_tz)

        current_cursor = max(now_local, start_work) if day_offset == 0 else start_work
        if current_cursor >= end_work: continue

        day_tasks = Task.objects.filter(user=task.user, status='pending', start_date__lt=end_work).exclude(id=task.id)
        if hasattr(Task, 'due_date'): day_tasks = day_tasks.filter(due_date__gt=start_work)

        combined_blocks = []
        for t in day_tasks:
            t_due = t.due_date.astimezone(current_tz) if hasattr(t,
                                                                 'due_date') and t.due_date else t.start_date.astimezone(
                current_tz) + duration
            t_start = t.start_date.astimezone(current_tz)
            combined_blocks.append({'start': t_start, 'end': t_due})

        try:
            routines = Routine.objects.filter(user=task.user)
            for r in routines:
                if r.active_days_list and current_day.weekday() in r.active_days_list:
                    if not Task.objects.filter(user=task.user, routine=r, original_routine_date=current_day,
                                               status='cancelled').exists():
                        r_s = timezone.make_aware(datetime.combine(current_day, r.start_time), current_tz)
                        r_e = timezone.make_aware(datetime.combine(current_day, r.end_time), current_tz)
                        if r.end_time < r.start_time: r_e += timedelta(days=1)
                        if r_s < end_work and r_e > start_work: combined_blocks.append({'start': r_s, 'end': r_e})
        except:
            pass

        combined_blocks.sort(key=lambda x: x['start'])

        for block in combined_blocks:
            t_start = block['start']
            t_due = block['end']

            while current_cursor + duration <= t_start and len(slots) < count:
                slots.append(current_cursor)
                current_cursor += timedelta(minutes=30)

            current_cursor = max(current_cursor, t_due)

        # Перевірка кінця дня
        while current_cursor + duration <= end_work and len(slots) < count:
            slots.append(current_cursor)
            current_cursor += timedelta(minutes=30)

    return slots


def get_task_main_markup(task_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Виконано", callback_data=f"done_{task_id}"),
        types.InlineKeyboardButton("⏳ Відкласти", callback_data=f"delay_{task_id}"),
        types.InlineKeyboardButton("🗑 Видалити", callback_data=f"delete_{task_id}")
    )
    return markup


def get_priority_icon(task):
    if not hasattr(task, 'priority'):
        return '🔹'

    if task.priority == 'high':
        return '🔴'
    elif task.priority == 'medium':
        return '🟡'
    elif task.priority == 'low':
        return '🟢'
    return '🔹'


def send_morning_briefing():
    now = timezone.localtime(timezone.now())
    yesterday = now.date() - timedelta(days=1)
    today = now.date()
    users = TelegramUser.objects.filter(chat_id__isnull=False)

    for tg_user in users:
        try:
            t_tasks = Task.objects.filter(user=tg_user.user, start_date__date=today).order_by('start_date')
            plan = f"☀️ <b>Твій розклад на сьогодні ({today.strftime('%d.%m')}):</b>\n\n"

            if t_tasks.exists():
                for t in t_tasks:
                    time_str = timezone.localtime(t.start_date).strftime('%H:%M')
                    p_icon = get_priority_icon(t)
                    plan += f"{p_icon} {time_str} — {t.title}\n"

                plan += "\n<i>🔴 Високий | 🟡 Середній | 🟢 Низький</i>"
            else:
                plan += "План порожній. ✨"

            bot.send_message(tg_user.chat_id, plan, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Помилка ранкового брифу: {e}")


@bot.message_handler(func=lambda message: message.text == "📋 Розклад на сьогодні")
def manual_schedule(message):
    try:
        tg_user = TelegramUser.objects.get(chat_id=message.chat.id)
        tasks = Task.objects.filter(user=tg_user.user, start_date__date=timezone.localtime().date()).order_by(
            'start_date')

        if not tasks.exists():
            bot.send_message(message.chat.id, "На сьогодні завдань немає. Відпочивай! ✨")
            return

        res = "📅 <b>Твій розклад:</b>\n\n"
        now = timezone.localtime()

        for t in tasks:
            task_dt = timezone.localtime(t.start_date)
            time_str = task_dt.strftime('%H:%M')
            p_icon = get_priority_icon(t)  # Отримуємо колір пріоритету

            if t.status == 'completed':
                icon = "✅"
                title = f"<s>{t.title}</s>"
            elif task_dt < now:
                icon = "⚠️"  # Значок попередження
                title = f"<b>{t.title}</b> <i>(Прострочено)</i>"
            else:
                icon = "⏳"
                title = t.title

            if t.status == 'completed':
                res += f"{icon} {time_str} — {title}\n"  # Для виконаних колір вже не важливий
            else:
                res += f"{p_icon} {icon} {time_str} — {title}\n"

        res += "\n<i>🔴 Високий | 🟡 Середній | 🟢 Низький</i>"
        bot.send_message(message.chat.id, res, parse_mode="HTML")
    except TelegramUser.DoesNotExist:
        bot.send_message(message.chat.id, "❌ Спочатку підключи бота на веб-сайті SmartTime!")
    except Exception as e:
        logger.error(f"Помилка manual_schedule: {e}")
        bot.send_message(message.chat.id, "❌ Сталася помилка при завантаженні розкладу.")

def send_task_reminders():
    now = timezone.now()
    tasks = Task.objects.filter(
        start_date__gte=now + timedelta(minutes=14),
        start_date__lte=now + timedelta(minutes=17),
        status='pending', notification_sent=False
    ).select_related('user')

    for task in tasks:
        tg_user = TelegramUser.objects.filter(user=task.user, chat_id__isnull=False).first()
        if tg_user:
            try:
                bot.send_message(
                    tg_user.chat_id,
                    f"⏰ <b>Нагадування!</b>\nО {timezone.localtime(task.start_date).strftime('%H:%M')} починається:\n👉 <b>{task.title}</b>",
                    parse_mode="HTML", reply_markup=get_task_main_markup(task.id)
                )
                task.notification_sent = True
                task.save(update_fields=['notification_sent'])
            except Exception as e:
                logger.error(e)


@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    data = call.data.split('_')
    action, task_id = data[0], data[1]

    try:
        task = Task.objects.get(id=task_id)
    except Task.DoesNotExist:
        return bot.edit_message_text("❌ Завдання було видалене з системи.", call.message.chat.id,
                                     call.message.message_id)

    try:
        if action == 'back':
            bot.edit_message_text(
                f"⏰ <b>Нагадування!</b>\nО {timezone.localtime(task.start_date).strftime('%H:%M')} починається:\n👉 <b>{task.title}</b>",
                call.message.chat.id, call.message.message_id, parse_mode="HTML",
                reply_markup=get_task_main_markup(task.id)
            )

        elif action == 'done':
            markup = types.InlineKeyboardMarkup()
            markup.row(types.InlineKeyboardButton("Ввести свій час ✏️", callback_data=f"logown_{task.id}"))
            markup.row(types.InlineKeyboardButton("🤷‍♀️ Не пам'ятаю", callback_data=f"time_{task.id}_0"))
            markup.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"back_{task.id}"))
            bot.edit_message_text(f"Скільки часу пішло на <b>'{task.title}'</b>?", call.message.chat.id,
                                  call.message.message_id, reply_markup=markup, parse_mode="HTML")

        elif action == 'time':
            duration = int(data[2])
            task.status = 'completed'
            if duration > 0: task.actual_duration = timedelta(minutes=duration)
            task.save()
            bot.edit_message_text(f"✅ Завдання <b>'{task.title}'</b> успішно виконано!", call.message.chat.id,
                                  call.message.message_id, parse_mode="HTML")

        elif action == 'logown':
            msg = bot.send_message(call.message.chat.id, "Введіть час (наприклад: '45', '1:20'):")
            bot.register_next_step_handler(msg, process_actual_time, task.id)

        elif action == 'delete':
            task.delete()
            bot.edit_message_text(f"🗑 Завдання видалено.", call.message.chat.id, call.message.message_id)

        elif action == 'delay':
            markup = types.InlineKeyboardMarkup()
            t30 = (timezone.localtime() + timedelta(minutes=30)).strftime('%H:%M')
            t60 = (timezone.localtime() + timedelta(hours=1)).strftime('%H:%M')
            markup.add(types.InlineKeyboardButton(f"Через 30 хв ({t30})", callback_data=f"set_{task.id}_{t30}"))
            markup.add(types.InlineKeyboardButton(f"Через 1 год ({t60})", callback_data=f"set_{task.id}_{t60}"))
            markup.add(types.InlineKeyboardButton("Ввести точний час ✏️", callback_data=f"manual_{task.id}"))
            markup.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"back_{task.id}"))
            bot.edit_message_text("На коли перенесемо завдання?", call.message.chat.id, call.message.message_id,
                                  reply_markup=markup)

        elif action == 'set':
            h, m = map(int, data[2].split(':'))
            local_dt = timezone.localtime(task.start_date)
            new_local_dt = local_dt.replace(hour=h, minute=m)
            if new_local_dt < timezone.localtime(): new_local_dt += timedelta(days=1)

            # ПЕРЕВІРКА КОНФЛІКТІВ ПРИ НАТИСКАННІ КНОПКИ
            warnings = validate_task_time(task, new_local_dt)

            if warnings:
                suggested_slots = get_suggested_slots(task, count=2)
                markup = types.InlineKeyboardMarkup()
                for slot in suggested_slots:
                    time_str = slot.strftime(
                        '%d.%m %H:%M') if slot.date() != timezone.localtime().date() else slot.strftime(
                        'Сьогодні %H:%M')
                    pass_str = slot.strftime('%Y-%m-%d-%H-%M')
                    markup.add(types.InlineKeyboardButton(f"🌟 Рекомендуємо: {time_str}",
                                                          callback_data=f"forceset_{task.id}_{pass_str}"))

                pass_force = new_local_dt.strftime('%Y-%m-%d-%H-%M')
                markup.add(types.InlineKeyboardButton("⚠️ Все одно перенести сюди",
                                                      callback_data=f"forceset_{task.id}_{pass_force}"))
                markup.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"delay_{task.id}"))

                msg_text = f"⚠️ <b>Виявлено конфлікт на {new_local_dt.strftime('%H:%M')}:</b>\n" + "\n".join(
                    [f"— {w}" for w in warnings])
                bot.edit_message_text(msg_text, call.message.chat.id, call.message.message_id, reply_markup=markup,
                                      parse_mode="HTML")
            else:
                task.start_date = new_local_dt
                if hasattr(task, 'due_date'): task.due_date = new_local_dt + (
                            task.planned_duration or timedelta(minutes=60))
                task.notification_sent = False
                task.save()
                bot.edit_message_text(f"✅ Успішно перенесено на <b>{new_local_dt.strftime('%d.%m %H:%M')}</b>",
                                      call.message.chat.id, call.message.message_id, parse_mode="HTML")

        elif action == 'forceset':
            parts = data[2].split('-')
            new_local_dt = timezone.make_aware(
                datetime(int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])))

            task.start_date = new_local_dt
            if hasattr(task, 'due_date'): task.due_date = new_local_dt + (
                        task.planned_duration or timedelta(minutes=60))
            task.notification_sent = False
            task.save()
            bot.edit_message_text(f"✅ Успішно перенесено на <b>{new_local_dt.strftime('%d.%m %H:%M')}</b>!",
                                  call.message.chat.id, call.message.message_id, parse_mode="HTML")

        elif action == 'manual':
            msg = bot.send_message(call.message.chat.id, "Введіть дату і час (наприклад: 25.04 21:00):")
            bot.register_next_step_handler(msg, process_manual_delay, task.id)

    except Exception as e:
        logger.error(f"Помилка: {e}")
        bot.answer_callback_query(call.id, "❌ Помилка.")


def process_actual_time(message, task_id):
    if check_escape_hatch(message):
        return
    try:
        task = Task.objects.get(id=task_id)
        minutes = parse_time_input(message.text)
        task.status = 'completed'
        task.actual_duration = timedelta(minutes=minutes)
        task.save()
        bot.send_message(message.chat.id, f"✅ Виконано (Витрачено: {minutes} хв)!")
    except:
        msg = bot.send_message(message.chat.id, "❌ Не зрозумів формат. Спробуй ще:")
        bot.register_next_step_handler(msg, process_actual_time, task_id)


def process_manual_delay(message, task_id):
    if check_escape_hatch(message):
        return
    try:
        task = Task.objects.get(id=task_id)
        parsed_dt = datetime.strptime(message.text.strip(), "%d.%m %H:%M")
        now = timezone.localtime()
        new_dt = timezone.make_aware(
            datetime(now.year, parsed_dt.month, parsed_dt.day, parsed_dt.hour, parsed_dt.minute))
        if new_dt < now - timedelta(days=1): new_dt = new_dt.replace(year=now.year + 1)

        # ПЕРЕВІРКА КОНФЛІКТІВ ПРИ РУЧНОМУ ВВОДІ
        warnings = validate_task_time(task, new_dt)

        if warnings:
            suggested_slots = get_suggested_slots(task, count=2)
            markup = types.InlineKeyboardMarkup()
            for slot in suggested_slots:
                time_str = slot.strftime(
                    '%d.%m %H:%M') if slot.date() != timezone.localtime().date() else slot.strftime('Сьогодні %H:%M')
                pass_str = slot.strftime('%Y-%m-%d-%H-%M')
                markup.add(types.InlineKeyboardButton(f"🌟 Рекомендуємо: {time_str}",
                                                      callback_data=f"forceset_{task.id}_{pass_str}"))

            pass_force = new_dt.strftime('%Y-%m-%d-%H-%M')
            markup.add(types.InlineKeyboardButton("⚠️ Все одно перенести сюди",
                                                  callback_data=f"forceset_{task.id}_{pass_force}"))
            markup.add(types.InlineKeyboardButton("🚫 Скасувати", callback_data=f"back_{task.id}"))

            msg_text = f"⚠️ <b>Виявлено конфлікт на {new_dt.strftime('%H:%M')}:</b>\n" + "\n".join(
                [f"— {w}" for w in warnings])
            msg_text += "\n\n<i>Ось найближчі вільні вікна:</i>"
            bot.send_message(message.chat.id, msg_text, parse_mode="HTML", reply_markup=markup)
        else:
            task.start_date = new_dt
            if hasattr(task, 'due_date'): task.due_date = new_dt + (task.planned_duration or timedelta(minutes=60))
            task.notification_sent = False
            task.save()
            bot.send_message(message.chat.id, f"✅ Успішно перенесено на <b>{new_dt.strftime('%d.%m %H:%M')}</b>",
                             parse_mode="HTML")

    except ValueError:
        msg = bot.send_message(message.chat.id, "❌ Неправильний формат! Спробуй <b>ДД.ММ ГГ:ХВ</b>:", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_manual_delay, task_id)


class Command(BaseCommand):
    def handle(self, *args, **options):
        scheduler = BackgroundScheduler(timezone=settings.TIME_ZONE)
        scheduler.add_jobstore(DjangoJobStore(), "default")
        scheduler.add_job(send_morning_briefing, 'cron', hour=16, minute=49, id='morning_brief_job',
                          replace_existing=True)
        scheduler.add_job(send_evening_report, 'cron', hour=16, minute=49, id='evening_brief_job',
                          replace_existing=True)
        scheduler.add_job(send_task_reminders, 'interval', minutes=1, id='reminder_job', replace_existing=True)
        scheduler.start()
        self.stdout.write(self.style.SUCCESS("🤖 Бот запущений з алгоритмами сайту!"))
        bot.polling(none_stop=True)

def get_main_menu_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("📋 Розклад на сьогодні"))
    return markup


@bot.message_handler(commands=['start'])
def start(message):
    text_parts = message.text.split()

    if len(text_parts) > 1:
        auth_code = text_parts[1]
        try:
            tg_user = TelegramUser.objects.get(auth_code=auth_code)

            tg_user.chat_id = message.chat.id
            tg_user.save()

            bot.send_message(
                message.chat.id,
                "✅ <b>Акаунт успішно підключено!</b>\n\nТепер ти отримуватимеш сюди нагадування та ранкові брифи. Бот повністю синхронізований з твоїм веб-профілем SmartTime.",
                parse_mode="HTML",
                reply_markup=get_main_menu_keyboard()
            )
            return

        except TelegramUser.DoesNotExist:
            bot.send_message(
                message.chat.id,
                "❌ Недійсний або застарілий код підключення. Будь ласка, згенеруй новий код на сайті."
            )
            return

    bot.send_message(
        message.chat.id,
        "👋 Привіт! Я — твій асистент SmartTime.\n\nЩоб я міг надсилати тобі розклад, будь ласка, перейди на веб-сайт у розділ 'Профіль' та натисни кнопку 'Підключити Telegram'.",
        reply_markup=get_main_menu_keyboard()
    )



def send_evening_report():
    now = timezone.localtime(timezone.now())
    today = now.date()
    users = TelegramUser.objects.filter(chat_id__isnull=False)

    for tg_user in users:
        try:
            tasks = Task.objects.filter(user=tg_user.user, start_date__date=today)
            if not tasks.exists():
                continue

            total_tasks = tasks.count()
            completed_tasks = tasks.filter(status='completed')
            completed_count = completed_tasks.count()
            pending_count = total_tasks - completed_count

            # 1. РОЗРАХУНОК ІНДЕКСУ ПРОДУКТИВНОСТІ
            productivity_score = int((completed_count / total_tasks) * 100)
            if productivity_score == 100:
                score_emoji = "🥇"
            elif productivity_score >= 70:
                score_emoji = "🥈"
            elif productivity_score >= 40:
                score_emoji = "🥉"
            else:
                score_emoji = "🔋"

            report = f"🌙 <b>Вечірні підсумки ({today.strftime('%d.%m')}):</b>\n\n"
            report += f"{score_emoji} <b>Індекс продуктивності: {productivity_score}%</b>\n\n"

            report += f"📊 <b>Статистика:</b>\n"
            report += f"🔹 Планувалось: {total_tasks}\n"
            report += f"✅ Виконано: {completed_count}\n"
            if pending_count > 0:
                report += f"❌ Не виконано: {pending_count}\n"

            # 2. АНАЛІТИКА ЧАСУ
            total_planned_mins = sum(
                [(t.planned_duration.total_seconds() / 60) for t in completed_tasks if t.planned_duration])
            total_actual_mins = sum(
                [(t.actual_duration.total_seconds() / 60) for t in completed_tasks if t.actual_duration])

            diff = total_actual_mins - total_planned_mins

            if total_actual_mins > 0 or total_planned_mins > 0:
                p_hours, p_mins = int(total_planned_mins // 60), int(total_planned_mins % 60)
                a_hours, a_mins = int(total_actual_mins // 60), int(total_actual_mins % 60)

                report += f"\n⏱ <b>Час (на виконані завдання):</b>\n"
                report += f"⏳ План: {p_hours} г {p_mins} хв\n"
                report += f"⌛️ Факт: {a_hours} г {a_mins} хв\n"

            # 3. SMART INSIGHT
            report += f"\n💡 <b>Smart-аналіз вашого дня:</b>\n"

            if pending_count > completed_count:
                # Якщо невиконаного більше, ніж виконаного
                report += "<i>Ви запланували занадто багато. На завтра рекомендуємо застосувати правило «Трьох пріоритетів»: виділіть лише 3 найважливіші завдання, а решту робіть за залишковим принципом.</i>\n"
            elif diff > 30:
                # Якщо витратили на 30+ хв більше, ніж планували
                report += "<i>Ви схильні дещо недооцінювати складність завдань (це нормально!). Рекомендуємо завтра закладати +20% буферного часу до кожного завдання.</i>\n"
            elif diff < -30:
                # Якщо зробили набагато швидше
                report += "<i>Ви працюєте значно швидше, ніж очікуєте! Чудовий фокус. Можливо, варто ставити більш амбітні цілі на завтра.</i>\n"
            elif productivity_score == 100:
                report += "<i>Ідеальне планування! Ваш очікуваний час майже повністю збігається з реальним, а всі завдання закрито. Зберігайте цей ритм!</i>\n"
            else:
                report += "<i>Ви рухаєтесь у хорошому темпі. Не забудьте переглянути завдання, що залишилися, та актуалізувати їх на завтра.</i>\n"

            report += "\n🌙 Солодких снів та до завтра!"

            bot.send_message(tg_user.chat_id, report, parse_mode="HTML")

        except Exception as e:
            logger.error(f"Помилка вечірнього звіту для {tg_user.chat_id}: {e}")


def check_escape_hatch(message):
    """Перевіряє, чи не натиснув користувач кнопку меню під час вводу тексту"""
    if message.text in ["📋 Розклад на сьогодні", "⚡ Вільна хвилинка", "/start"]:
        bot.clear_step_handler_by_chat_id(message.chat.id)  # Скидаємо режим очікування

        if message.text == "📋 Розклад на сьогодні":
            manual_schedule(message)
        elif message.text == "/start":
            start(message)
        return True
    return False