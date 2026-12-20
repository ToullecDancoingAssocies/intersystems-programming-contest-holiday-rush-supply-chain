"""Calendar boundaries for comparable completed profitability periods."""
from datetime import datetime, date, time as day_time, timedelta


def previous_month(day):
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def period_pairs(game_start, now):
    """Only compare two complete ISO weeks, months or years inside the game."""
    day = now.date()
    monday = day - timedelta(days=day.weekday())
    current_month = day.replace(day=1)
    current_year = date(day.year, 1, 1)
    previous_month_start = previous_month(current_month)
    previous_year_start = date(day.year-1, 1, 1)
    pairs = [
        ('WEEK', monday-timedelta(days=14), monday-timedelta(days=8), monday-timedelta(days=7), monday-timedelta(days=1)),
        ('MONTH', previous_month(previous_month_start), previous_month_start-timedelta(days=1), previous_month_start, current_month-timedelta(days=1)),
        ('YEAR', date(day.year-2, 1, 1), previous_year_start-timedelta(days=1), previous_year_start, current_year-timedelta(days=1)),
    ]
    return [entry for entry in pairs if game_start <= datetime.combine(entry[1], day_time.min)]


def completed_pairs(game_start, now):
    """Yield all comparable periods, including checkpoints missed during downtime."""
    start_day, today = game_start.date(), now.date()
    monday = start_day - timedelta(days=start_day.weekday())
    if datetime.combine(monday, day_time.min) < game_start:
        monday += timedelta(days=7)
    previous = monday
    while previous + timedelta(days=14) <= today:
        following = previous + timedelta(days=7)
        yield ('WEEK', previous, following - timedelta(days=1), following, following + timedelta(days=6))
        previous = following
    previous = start_day.replace(day=1)
    if datetime.combine(previous, day_time.min) < game_start:
        previous = (previous.replace(day=28) + timedelta(days=4)).replace(day=1)
    while True:
        following = (previous.replace(day=28) + timedelta(days=4)).replace(day=1)
        after = (following.replace(day=28) + timedelta(days=4)).replace(day=1)
        if after > today:
            break
        yield ('MONTH', previous, following - timedelta(days=1), following, after - timedelta(days=1))
        previous = following
    year = start_day.year if datetime(start_day.year, 1, 1) >= game_start else start_day.year + 1
    while year + 2 <= today.year:
        yield ('YEAR', date(year, 1, 1), date(year, 12, 31), date(year + 1, 1, 1), date(year + 1, 12, 31))
        year += 1
