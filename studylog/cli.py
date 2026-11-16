import argparse
import csv
import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

from . import storage


def parse_day(value):
    try:
        day = date.fromisoformat(value)
        if day.isoformat() == value:
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("укажите дату в формате ГГГГ-ММ-ДД")


def parse_subject(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("укажите название предмета")
    return value


def parse_minutes(value):
    try:
        minutes = int(value)
        if 1 <= minutes <= 1440:
            return minutes
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("укажите целое число от 1 до 1440")


def add_filters(parser):
    parser.add_argument("--from", dest="start", type=parse_day, help="начало периода включительно")
    parser.add_argument("--to", dest="end", type=parse_day, help="конец периода включительно")
    parser.add_argument("--subject", type=parse_subject, help="предмет")


def get_filters(args):
    return {
        "start": args.start,
        "end": args.end,
        "subject": storage.subject_key(args.subject) if args.subject else None,
    }


def create_parser():
    parser = argparse.ArgumentParser(description="Трекер времени на учёбу")
    parser.add_argument(
        "--db", type=Path, default=Path("studylog.sqlite3"),
        help="путь к базе SQLite (по умолчанию studylog.sqlite3)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="записать занятие")
    add.add_argument("subject", type=parse_subject, help="предмет")
    add.add_argument("minutes", type=parse_minutes, help="длительность в минутах")
    add.add_argument("--date", type=parse_day, help="дата занятия, по умолчанию сегодня")
    add.add_argument("--note", default="", help="заметка")

    edit = commands.add_parser("edit", help="изменить занятие по ID")
    edit.add_argument("id", type=int, help="ID занятия")
    edit.add_argument("--subject", type=parse_subject, help="предмет")
    edit.add_argument("--minutes", type=parse_minutes, help="длительность в минутах")
    edit.add_argument("--date", type=parse_day, help="дата занятия")
    edit.add_argument("--note", help="заметка, пустая строка удаляет её")

    delete = commands.add_parser("delete", help="удалить занятие по ID")
    delete.add_argument("id", type=int, help="ID занятия")

    add_filters(commands.add_parser("list", help="показать занятия"))
    report = commands.add_parser("report", help="подсчитать учебное время")
    add_filters(report)
    report.add_argument(
        "--by", choices=("subject", "week"), default="subject",
        help="группировка по предметам или неделям",
    )
    export = commands.add_parser("export", help="выгрузить занятия в CSV")
    add_filters(export)
    export.add_argument("path", type=Path, help="путь к новому CSV-файлу")

    return parser


def show_sessions(db, filters):
    rows = storage.sessions(db, filters).fetchall()
    if not rows:
        print("Занятий по заданным фильтрам нет.")
        return

    for session_id, day, subject, minutes, note in rows:
        suffix = f" — {note}" if note else ""
        print(f"#{session_id}  {day}  {subject}  {minutes} мин{suffix}")


def duration(minutes):
    hours, remainder = divmod(minutes, 60)
    return f"{hours} ч {remainder} мин" if hours else f"{remainder} мин"


def show_report(db, filters, group):
    rows = storage.report(db, filters, group).fetchall()
    if not rows:
        print("За этот период занятий нет.")
        return

    for label, amount, minutes in rows:
        print(f"{label}  {duration(minutes)}  (занятий: {amount})")
    total = sum(row[2] for row in rows)
    print(f"Итого: {duration(total)}")


def export_sessions(db, filters, path):
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("id", "date", "subject", "minutes", "note"))
        writer.writerows(storage.sessions(db, filters))
    print(f"Выгрузка сохранена в {path}")


def run_command(db, args):
    if args.command == "add":
        day = args.date or date.today().isoformat()
        session_id = storage.add_session(db, args.subject, day, args.minutes, args.note)
        return f"Добавлено занятие #{session_id}."
    elif args.command == "edit":
        if not storage.edit_session(db, args.id, args.subject, args.date, args.minutes, args.note):
            raise ValueError(f"занятие #{args.id} не найдено")
        return f"Обновлено занятие #{args.id}."
    elif args.command == "delete":
        if not storage.delete_session(db, args.id):
            raise ValueError(f"занятие #{args.id} не найдено")
        return f"Удалено занятие #{args.id}."
    elif args.command == "list":
        show_sessions(db, get_filters(args))
    elif args.command == "report":
        show_report(db, get_filters(args), args.by)
    elif args.command == "export":
        export_sessions(db, get_filters(args), args.path)


def main(argv=None):
    parser = create_parser()
    args = parser.parse_args(argv)
    if args.command in ("list", "report", "export"):
        if args.start and args.end and args.start > args.end:
            parser.error("--from должна быть не позже --to")
    if args.command == "edit":
        if all(value is None for value in (args.subject, args.date, args.minutes, args.note)):
            parser.error("укажите хотя бы одно поле для изменения")

    try:
        with closing(sqlite3.connect(args.db)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(storage.SCHEMA)
            with db:
                message = run_command(db, args)
            if message:
                print(message)
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0
