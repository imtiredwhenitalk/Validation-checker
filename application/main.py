import argparse
import sys
from pathlib import Path

from application.report import (
    write_html_report,
    write_protocol_report,
    write_text_report,
    write_valid_emails_report,
)
from backend.email_file import EmailRecord, load_email_records
from backend.email_validator import ValidationResult, ValidationStatus, check_email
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
            "Також може перевіряти актуальність пароля через IMAP та POP3."
        ),
        usage=(
            "%(prog)s [АДРЕСА] [--file ФАЙЛ] [--report ШЛЯХ] "
            "[--text-report ШЛЯХ] [--valid-output ШЛЯХ] [--check-imap] [--check-pop3]"
        ),
        add_help=False,
    )
    positional = parser.add_argument_group("Позиційні аргументи")
    options = parser.add_argument_group("Параметри")
    options.add_argument("-h", "--help", action="help", help="Показати це повідомлення та завершити роботу")
    positional.add_argument("email", nargs="?", metavar="АДРЕСА", help="Перевірити одну email-адресу")
    options.add_argument("--file", type=Path, metavar="ФАЙЛ", help="JSON/TXT файл зі списком адрес (за замовчуванням — emails/email.json)")
    options.add_argument("--service", metavar="НАЗВА", help="Назва сервісу для записів з TXT (наприклад: timeweb, beget). Для JSON теж може перевизначити service.")
    options.add_argument("--report", type=Path, metavar="ШЛЯХ", help="Шлях для HTML-звіту DNS-перевірки")
    options.add_argument("--text-report", type=Path, metavar="ШЛЯХ", help="Шлях для текстового звіту DNS-перевірки")
    options.add_argument("--valid-output", type=Path, metavar="ШЛЯХ", help="Шлях для текстового файлу з валідними адресами")

    # IMAP / POP3
    options.add_argument("--check-imap", action="store_true", help="Перевірити вхід по IMAP (SSL) за логіном/паролем/сервісом.")
    options.add_argument("--check-pop3", action="store_true", help="Перевірити вхід по POP3 (SSL) за логіном/паролем/сервісом.")
    options.add_argument("--imap-report-html", type=Path, metavar="ШЛЯХ", help="Шлях для HTML-звіту IMAP")
    options.add_argument("--pop3-report-html", type=Path, metavar="ШЛЯХ", help="Шлях для HTML-звіту POP3")
    options.add_argument("--protocol-timeout", type=int, default=20, metavar="СЕК", help="Таймаут IMAP/POP3 підключення (секунди, за замовчуванням 20).")

    options.add_argument("--only-valid", action="store_true", help="Для перевірок IMAP/POP3 брати лише адреси з валідним DNS-маршрутом.")
    options.add_argument("--offset", type=int, default=0, metavar="N", help="Пропустити перші N записів (для запуску по частинах).")
    options.add_argument("--limit", type=int, default=0, metavar="N", help="Перевірити не більше N записів (0 = без ліміту).")
    options.add_argument("--report-prefix", metavar="NAME", help="Префікс імені файлів звітів (зручно при паралельному запуску).")
    return parser


def _status_label(status: object) -> str:
    name = getattr(status, "value", str(status)).upper()
    if name in {"VALID", "SUCCESS"}:
        return "ПРОЙШЛО"
    if name in {"INVALID", "FAILED"}:
        return "НЕ ПРОЙШЛО"
    return "ПОМИЛКА"


def _print_grouped_summary(title: str, rows: list[tuple[str, str, str, object]], ok_statuses: tuple[object, ...], fail_statuses: tuple[object, ...]) -> None:
    print("")
    print(f"=== {title}: підсумок ===")
    passed = [(e, s, r) for e, s, _p, r in rows if r.status in ok_statuses]
    failed = [(e, s, r) for e, s, _p, r in rows if r.status in fail_statuses]
    errors = [(e, s, r) for e, s, _p, r in rows if r.status not in (*ok_statuses, *fail_statuses)]

    print(f"Пройшли ({len(passed)}):")
    if passed:
        for email, service, result in passed:
            print(f"  + {email} ({service}) — {result.message}")
    else:
        print("  (немає)")

    print(f"Не пройшли ({len(failed)}):")
    if failed:
        for email, service, result in failed:
            print(f"  - {email} ({service}) — {result.message}")
    else:
        print("  (немає)")

    print(f"Помилки перевірки ({len(errors)}):")
    if errors:
        for email, service, result in errors:
            print(f"  ! {email} ({service}) — {result.message}")
    else:
        print("  (немає)")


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
        print(f"  -> {_status_label(result.status)}: {result.message}")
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


def _report_paths(args: argparse.Namespace, source_file: Path | None, *, explicit_file: bool) -> dict[str, Path]:
    base = Path(__file__).resolve().parents[1] / "reports"
    prefix = (args.report_prefix or "").strip()
    if not prefix and explicit_file and source_file is not None:
        # Auto-prefix by source file name to avoid collisions in parallel runs.
        prefix = source_file.stem

    def pick(explicit: Path | None, default_name: str) -> Path:
        if explicit is not None:
            return explicit
        return base / f"{prefix}_{default_name}" if prefix else base / default_name

    # For backward-compatible default run keep old names.
    if not prefix:
        return {
            "report": args.report or base / "email_check_report.html",
            "text": args.text_report or base / "email_check_report.txt",
            "valid": args.valid_output or base / "valid_emails.txt",
            "imap": args.imap_report_html or base / "imap_check_report.html",
            "pop3": args.pop3_report_html or base / "pop3_check_report.html",
        }

    return {
        "report": pick(args.report, "dns_report.html"),
        "text": pick(args.text_report, "dns_report.txt"),
        "valid": pick(args.valid_output, "valid_emails.txt"),
        "imap": pick(args.imap_report_html, "imap_report.html"),
        "pop3": pick(args.pop3_report_html, "pop3_report.html"),
    }


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    if args.email is not None and args.file is not None:
        parser.error("вкажіть email-адресу або --file, але не обидва варіанти")
    if (args.check_imap or args.check_pop3) and args.email is not None:
        parser.error("для перевірки IMAP/POP3 використовуйте --file (JSON/TXT з email:password)")

    source_file: Path | None = None
    # Load records
    if args.email is not None:
        service = (args.service or "Не вказано").strip() or "Не вказано"
        email_records = [EmailRecord(email=args.email, service=service)]
    else:
        source_file = (
            args.file
            or Path(__file__).resolve().parents[1] / "emails" / "email.json"
        )
        try:
            email_records = load_email_records(source_file, default_service=args.service)
        except (OSError, ValueError) as error:
            print(f"ПОМИЛКА: {error}", file=sys.stderr)
            return 2

    total_loaded = len(email_records)
    offset = max(0, int(args.offset or 0))
    limit = max(0, int(args.limit or 0))
    if offset or limit:
        end = offset + limit if limit else None
        email_records = email_records[offset:end]
        print(f"Вибрано записів: {len(email_records)} (з {total_loaded}, offset={offset}, limit={limit or 'всі'})")

    if not email_records:
        print("ПОМИЛКА: після застосування offset/limit не залишилось записів.", file=sys.stderr)
        return 2

    paths = _report_paths(args, source_file, explicit_file=args.file is not None)

    # DNS/format validation (always performed, as before)
    domain_cache: dict[str, ValidationResult] = {}
    counts = {status: 0 for status in ValidationStatus}
    results: list[tuple[str, str, str, ValidationResult]] = []
    print("=== Перевірка формату та DNS-маршруту ===")
    for record in email_records:
        result = check_email(record.email, domain_cache)
        counts[result.status] += 1
        results.append((record.email, record.service, record.password, result))
        print(f"[{_status_label(result.status)}] {record.email} ({record.service}): {result.message}")

    report_path = paths["report"]
    text_report_path = paths["text"]
    valid_output_path = paths["valid"]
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
    _print_grouped_summary(
        "DNS/формат",
        results,
        ok_statuses=(ValidationStatus.VALID,),
        fail_statuses=(ValidationStatus.INVALID,),
    )

    # Select records for credential checks
    records_for_checks = email_records
    if args.only_valid and (args.check_imap or args.check_pop3):
        valid_emails = {
            email for email, _service, _password, result in results
            if result.status is ValidationStatus.VALID
        }
        records_for_checks = [r for r in email_records if r.email in valid_emails]
        print(
            f"Для перевірок IMAP/POP3 відібрано {len(records_for_checks)} "
            f"з {len(email_records)} (лише з валідним маршрутом)."
        )

    imap_exit_code = 0
    pop3_exit_code = 0

    if args.check_imap:
        print("")
        print("=== Перевірка IMAP-входу (пароль) ===")
        imap_results = _run_protocol_checks(
            records_for_checks,
            protocol_name="IMAP",
            checker=check_imap_login,
            timeout=args.protocol_timeout,
        )
        imap_report_html_path = paths["imap"]
        try:
            write_protocol_report("IMAP", imap_results, Path(""), imap_report_html_path)
        except OSError as error:
            print(f"ПОМИЛКА: не вдалося створити IMAP звіт: {error}", file=sys.stderr)
            return 2
        print(f"IMAP звіт (HTML): {imap_report_html_path}")
        _print_grouped_summary(
            "IMAP",
            imap_results,
            ok_statuses=(MailProtocolStatus.SUCCESS,),
            fail_statuses=(MailProtocolStatus.FAILED,),
        )
        imap_exit_code = _protocol_exit_code(imap_results)

    if args.check_pop3:
        print("")
        print("=== Перевірка POP3-входу (пароль) ===")
        pop3_results = _run_protocol_checks(
            records_for_checks,
            protocol_name="POP3",
            checker=check_pop3_login,
            timeout=args.protocol_timeout,
        )
        pop3_report_html_path = paths["pop3"]
        try:
            write_protocol_report("POP3", pop3_results, Path(""), pop3_report_html_path)
        except OSError as error:
            print(f"ПОМИЛКА: не вдалося створити POP3 звіт: {error}", file=sys.stderr)
            return 2
        print(f"POP3 звіт (HTML): {pop3_report_html_path}")
        _print_grouped_summary(
            "POP3",
            pop3_results,
            ok_statuses=(MailProtocolStatus.SUCCESS,),
            fail_statuses=(MailProtocolStatus.FAILED,),
        )
        pop3_exit_code = _protocol_exit_code(pop3_results)

    # Preserve original exit semantics for DNS checks, but surface protocol failures too.
    if counts[ValidationStatus.ERROR]:
        return 2
    if imap_exit_code == 2 or pop3_exit_code == 2:
        return 2
    if counts[ValidationStatus.INVALID]:
        return 1
    if imap_exit_code == 1 or pop3_exit_code == 1:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
