import argparse
import sys
from pathlib import Path

from application.report import (
    write_html_report,
    write_text_report,
    write_valid_emails_report,
)
from backend.email_file import EmailRecord, load_email_records
from backend.email_validator import ValidationResult, ValidationStatus, check_email


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Перевірка формату email-адреси та поштового маршруту домену. "
            "Існування конкретної скриньки не перевіряється."
        ),
        usage=(
            "%(prog)s [АДРЕСА] [--file ФАЙЛ] [--report ШЛЯХ] "
            "[--text-report ШЛЯХ] [--valid-output ШЛЯХ]"
        ),
        add_help=False,
    )
    positional = parser.add_argument_group("Позиційні аргументи")
    options = parser.add_argument_group("Параметри")
    options.add_argument(
        "-h",
        "--help",
        action="help",
        help="Показати це повідомлення та завершити роботу",
    )
    positional.add_argument(
        "email",
        nargs="?",
        metavar="АДРЕСА",
        help="Перевірити одну email-адресу",
    )
    options.add_argument(
        "--file",
        type=Path,
        metavar="ФАЙЛ",
        help="JSON-файл зі списком адрес (за замовчуванням — emails/email.json)",
    )
    options.add_argument(
        "--report",
        type=Path,
        metavar="ШЛЯХ",
        help="Шлях для HTML-звіту (за замовчуванням — reports/email_check_report.html)",
    )
    options.add_argument(
        "--text-report",
        type=Path,
        metavar="ШЛЯХ",
        help="Шлях для текстового звіту (за замовчуванням — reports/email_check_report.txt)",
    )
    options.add_argument(
        "--valid-output",
        type=Path,
        metavar="ШЛЯХ",
        help="Шлях для текстового файлу з валідними адресами (за замовчуванням — reports/valid_emails.txt)",
    )
    args = parser.parse_args()

    if args.email is not None and args.file is not None:
        parser.error("вкажіть email-адресу або --file, але не обидва варіанти")

    if args.email is not None:
        email_records = [EmailRecord(email=args.email, service="Не вказано")]
    else:
        path = (
            args.file
            or Path(__file__).resolve().parents[1] / "emails" / "email.json"
        )
        try:
            email_records = load_email_records(path)
        except (OSError, ValueError) as error:
            print(f"ПОМИЛКА: {error}", file=sys.stderr)
            return 2

    domain_cache: dict[str, ValidationResult] = {}
    counts = {status: 0 for status in ValidationStatus}
    results: list[tuple[str, str, str, ValidationResult]] = []
    for record in email_records:
        result = check_email(record.email, domain_cache)
        counts[result.status] += 1
        results.append((record.email, record.service, record.password, result))
        print(f"{record.email} ({record.service}): {result.message}")

    report_path = (
        args.report
        or Path(__file__).resolve().parents[1]
        / "reports"
        / "email_check_report.html"
    )
    text_report_path = (
        args.text_report
        or Path(__file__).resolve().parents[1]
        / "reports"
        / "email_check_report.txt"
    )
    valid_output_path = (
        args.valid_output
        or Path(__file__).resolve().parents[1]
        / "reports"
        / "valid_emails.txt"
    )
    try:
        write_html_report(results, report_path)
        write_text_report(results, text_report_path)
        write_valid_emails_report(results, valid_output_path)
    except OSError as error:
        print(f"ПОМИЛКА: не вдалося створити звіт: {error}", file=sys.stderr)
        return 2

    print(f"HTML-звіт: {report_path}")
    print(f"Текстовий звіт: {text_report_path}")
    print(f"Валідні адреси (текст): {valid_output_path}")
    print(
        "Підсумок: "
        f"{counts[ValidationStatus.VALID]} успішно, "
        f"{counts[ValidationStatus.INVALID]} не пройшли перевірку, "
        f"{counts[ValidationStatus.ERROR]} помилок"
    )

    if counts[ValidationStatus.ERROR]:
        return 2
    if counts[ValidationStatus.INVALID]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
