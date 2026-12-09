import argparse
import sys
from pathlib import Path

from application.report import (
    write_html_report,
    write_login_report,
    write_protocol_report,
    write_text_report,
    write_valid_emails_report,
)
from backend.email_file import EmailRecord, load_email_records
from backend.email_validator import ValidationResult, ValidationStatus, check_email
from backend.login_checker import LoginResult, LoginStatus, check_account_login
from backend.protocol_checker import (
    MailProtocolResult,
    MailProtocolStatus,
    check_imap_login,
    check_pop3_login,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Перевірка формату email-адреси та поштового маршруту домену. "
            "Також може перевіряти актуальність пароля через вхід у веб-пошту (Selenium), IMAP та POP3."
        ),
        usage=(
            "%(prog)s [АДРЕСА] [--file ФАЙЛ] [--report ШЛЯХ] "
            "[--text-report ШЛЯХ] [--valid-output ШЛЯХ] [--check-login] [--check-imap] [--check-pop3]"
        ),
        add_help=False,
    )
    positional = parser.add_argument_group("Позиційні аргументи")
    options = parser.add_argument_group("Параметри")
    options.add_argument("-h", "--help", action="help", help="Показати це повідомлення та завершити роботу")
    positional.add_argument("email", nargs="?", metavar="АДРЕСА", help="Перевірити одну email-адресу")
    options.add_argument("--file", type=Path, metavar="ФАЙЛ", help="JSON-файл зі списком адрес (за замовчуванням — emails/email.json)")
    options.add_argument("--report", type=Path, metavar="ШЛЯХ", help="Шлях для HTML-звіту DNS-перевірки (за замовчуванням — reports/email_check_report.html)")
    options.add_argument("--text-report", type=Path, metavar="ШЛЯХ", help="Шлях для текстового звіту DNS-перевірки (за замовчуванням — reports/email_check_report.txt)")
    options.add_argument("--valid-output", type=Path, metavar="ШЛЯХ", help="Шлях для текстового файлу з валідними адресами (за замовчуванням — reports/valid_emails.txt)")

    # Selenium web login
    options.add_argument("--check-login", action="store_true", help="Перевірити вхід у веб-пошту (Selenium) за логіном/паролем/сервісом з JSON.")
    options.add_argument("--login-report", type=Path, metavar="ШЛЯХ", help="Шлях для текстового звіту перевірки входу (за замовчуванням — reports/login_check_report.txt)")
    options.add_argument("--login-report-html", type=Path, metavar="ШЛЯХ", help="Шлях для HTML-звіту перевірки входу (за замовчуванням — reports/login_check_report.html)")
    options.add_argument("--no-headless", action="store_true", help="Показувати вікно браузера під час Selenium-перевірки.")
    options.add_argument("--login-timeout", type=int, default=25, metavar="СЕК", help="Таймаут для Selenium-перевірки входу (секунди, за замовчуванням 25).")

    # IMAP / POP3
    options.add_argument("--check-imap", action="store_true", help="Перевірити вхід по IMAP (SSL) за логіном/паролем/сервісом з JSON.")
    options.add_argument("--check-pop3", action="store_true", help="Перевірити вхід по POP3 (SSL) за логіном/паролем/сервісом з JSON.")
    options.add_argument("--imap-report", type=Path, metavar="ШЛЯХ", help="Шлях для текстового звіту IMAP (за замовчуванням — reports/imap_check_report.txt)")
    options.add_argument("--imap-report-html", type=Path, metavar="ШЛЯХ", help="Шлях для HTML-звіту IMAP (за замовчуванням — reports/imap_check_report.html)")
    options.add_argument("--pop3-report", type=Path, metavar="ШЛЯХ", help="Шлях для текстового звіту POP3 (за замовчуванням — reports/pop3_check_report.txt)")
    options.add_argument("--pop3-report-html", type=Path, metavar="ШЛЯХ", help="Шлях для HTML-звіту POP3 (за замовчуванням — reports/pop3_check_report.html)")
    options.add_argument("--protocol-timeout", type=int, default=20, metavar="СЕК", help="Таймаут IMAP/POP3 підключення (секунди, за замовчуванням 20).")

    options.add_argument("--only-valid", action="store_true", help="Для перевірок входу/IMAP/POP3 брати лише адреси з валідним DNS-маршрутом.")
    return parser


def _run_login_checks(
    records: list[EmailRecord],
    *,
    headless: bool,
    timeout: int,
) -> list[tuple[str, str, str, LoginResult]]:
    results: list[tuple[str, str, str, LoginResult]] = []
    total = len(records)
    for index, record in enumerate(records, start=1):
        print(f"[{index}/{total}] WEB login: {record.email} ({record.service}) ...")
        result = check_account_login(
            email=record.email,
            password=record.password,
            service=record.service,
            timeout=timeout,
            headless=headless,
        )
        results.append((record.email, record.service, record.password, result))
        print(f"  -> {result.status.value}: {result.message}")
    return results


def _run_protocol_checks(
    records: list[EmailRecord],
    *,
    protocol_name: str,
    checker,
    timeout: int,
) -> list[tuple[str, str, str, MailProtocolResult]]:
    results: list[tuple[str, str, str, MailProtocolResult]] = []
    total = len(records)
    for index, record in enumerate(records, start=1):
        print(f"[{index}/{total}] {protocol_name}: {record.email} ({record.service}) ...")
        result = checker(
            email=record.email,
            password=record.password,
            service=record.service,
            timeout=timeout,
        )
        results.append((record.email, record.service, record.password, result))
        print(f"  -> {result.status.value}: {result.message}")
    return results


def _protocol_exit_code(results: list[tuple[str, str, str, MailProtocolResult]]) -> int:
    counts = {status: 0 for status in MailProtocolStatus}
    for _email, _service, _password, result in results:
        counts[result.status] += 1
    if counts[MailProtocolStatus.ERROR]:
        return 2
    if counts[MailProtocolStatus.FAILED]:
        return 1
    return 0


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    if args.email is not None and args.file is not None:
        parser.error("вкажіть email-адресу або --file, але не обидва варіанти")
    if (args.check_login or args.check_imap or args.check_pop3) and args.email is not None:
        parser.error("для перевірки входу/IMAP/POP3 використовуйте --file (JSON з email/password/service)")

    # Load records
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

    # DNS/format validation (always performed, as before)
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
        or Path(__file__).resolve().parents[1] / "reports" / "email_check_report.html"
    )
    text_report_path = (
        args.text_report
        or Path(__file__).resolve().parents[1] / "reports" / "email_check_report.txt"
    )
    valid_output_path = (
        args.valid_output
        or Path(__file__).resolve().parents[1] / "reports" / "valid_emails.txt"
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

    # Select records for credential checks
    records_for_checks = email_records
    if args.only_valid and (args.check_login or args.check_imap or args.check_pop3):
        valid_emails = {
            email for email, _service, _password, result in results
            if result.status is ValidationStatus.VALID
        }
        records_for_checks = [r for r in email_records if r.email in valid_emails]
        print(
            f"Для перевірок входу/протоколів відібрано {len(records_for_checks)} "
            f"з {len(email_records)} (лише з валідним маршрутом)."
        )

    login_exit_code = 0
    imap_exit_code = 0
    pop3_exit_code = 0

    if args.check_login:
        login_results = _run_login_checks(
            records_for_checks,
            headless=not args.no_headless,
            timeout=args.login_timeout,
        )
        login_report_path = args.login_report or Path(__file__).resolve().parents[1] / "reports" / "login_check_report.txt"
        login_report_html_path = args.login_report_html or Path(__file__).resolve().parents[1] / "reports" / "login_check_report.html"
        try:
            write_login_report(login_results, login_report_path, login_report_html_path)
        except OSError as error:
            print(f"ПОМИЛКА: не вдалося створити звіт входу: {error}", file=sys.stderr)
            return 2
        login_counts = {status: 0 for status in LoginStatus}
        for _email, _service, _password, login_result in login_results:
            login_counts[login_result.status] += 1
        print(f"Звіт перевірки входу (текст): {login_report_path}")
        print(f"Звіт перевірки входу (HTML): {login_report_html_path}")
        print(
            "Підсумок WEB входу: "
            f"{login_counts[LoginStatus.SUCCESS]} успішно, "
            f"{login_counts[LoginStatus.FAILED]} не пройшли, "
            f"{login_counts[LoginStatus.ERROR]} помилок"
        )
        if login_counts[LoginStatus.ERROR]:
            login_exit_code = 2
        elif login_counts[LoginStatus.FAILED]:
            login_exit_code = 1

    if args.check_imap:
        imap_results = _run_protocol_checks(
            records_for_checks,
            protocol_name="IMAP",
            checker=check_imap_login,
            timeout=args.protocol_timeout,
        )
        imap_report_path = args.imap_report or Path(__file__).resolve().parents[1] / "reports" / "imap_check_report.txt"
        imap_report_html_path = args.imap_report_html or Path(__file__).resolve().parents[1] / "reports" / "imap_check_report.html"
        try:
            write_protocol_report("IMAP", imap_results, imap_report_path, imap_report_html_path)
        except OSError as error:
            print(f"ПОМИЛКА: не вдалося створити IMAP звіт: {error}", file=sys.stderr)
            return 2
        imap_counts = {status: 0 for status in MailProtocolStatus}
        for _e, _s, _p, r in imap_results:
            imap_counts[r.status] += 1
        print(f"IMAP звіт (текст): {imap_report_path}")
        print(f"IMAP звіт (HTML): {imap_report_html_path}")
        print(
            "Підсумок IMAP: "
            f"{imap_counts[MailProtocolStatus.SUCCESS]} успішно, "
            f"{imap_counts[MailProtocolStatus.FAILED]} не пройшли, "
            f"{imap_counts[MailProtocolStatus.ERROR]} помилок"
        )
        imap_exit_code = _protocol_exit_code(imap_results)

    if args.check_pop3:
        pop3_results = _run_protocol_checks(
            records_for_checks,
            protocol_name="POP3",
            checker=check_pop3_login,
            timeout=args.protocol_timeout,
        )
        pop3_report_path = args.pop3_report or Path(__file__).resolve().parents[1] / "reports" / "pop3_check_report.txt"
        pop3_report_html_path = args.pop3_report_html or Path(__file__).resolve().parents[1] / "reports" / "pop3_check_report.html"
        try:
            write_protocol_report("POP3", pop3_results, pop3_report_path, pop3_report_html_path)
        except OSError as error:
            print(f"ПОМИЛКА: не вдалося створити POP3 звіт: {error}", file=sys.stderr)
            return 2
        pop3_counts = {status: 0 for status in MailProtocolStatus}
        for _e, _s, _p, r in pop3_results:
            pop3_counts[r.status] += 1
        print(f"POP3 звіт (текст): {pop3_report_path}")
        print(f"POP3 звіт (HTML): {pop3_report_html_path}")
        print(
            "Підсумок POP3: "
            f"{pop3_counts[MailProtocolStatus.SUCCESS]} успішно, "
            f"{pop3_counts[MailProtocolStatus.FAILED]} не пройшли, "
            f"{pop3_counts[MailProtocolStatus.ERROR]} помилок"
        )
        pop3_exit_code = _protocol_exit_code(pop3_results)

    # Exit code priority: any ERROR -> 2, else any FAILED -> 1, else DNS invalid -> 1, else 0
    if counts[ValidationStatus.ERROR] or login_exit_code == 2 or imap_exit_code == 2 or pop3_exit_code == 2:
        return 2
    if login_exit_code == 1 or imap_exit_code == 1 or pop3_exit_code == 1:
        return 1
    if counts[ValidationStatus.INVALID]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
