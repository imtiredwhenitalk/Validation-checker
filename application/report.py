import html
from datetime import datetime
from pathlib import Path

from backend.email_validator import ValidationResult, ValidationStatus


_STATUS_TITLES = {
    ValidationStatus.VALID: "Поштовий маршрут знайдено",
    ValidationStatus.INVALID: "Перевірку не пройдено",
    ValidationStatus.ERROR: "Помилки перевірки",
}


def _section(
    title: str,
    results: list[tuple[str, str, str, ValidationResult]],
    *,
    show_explanation: bool = True,
) -> str:
    if show_explanation:
        rows = "\n".join(
            "<tr>"
            f"<td>{html.escape(email, quote=True)}</td>"
            f"<td>{html.escape(service, quote=True)}</td>"
            f"<td>{html.escape(result.message, quote=True)}</td>"
            "</tr>"
            for email, service, _password, result in results
        )
        if not rows:
            rows = '<tr><td colspan="3">Записів немає.</td></tr>'
        header = "<tr><th>Email-адреса</th><th>Сервіс</th><th>Пояснення</th></tr>"
    else:
        rows = "\n".join(
            "<tr>"
            f"<td>{html.escape(email, quote=True)}</td>"
            f"<td>{html.escape(service, quote=True)}</td>"
            "</tr>"
            for email, service, _password, result in results
        )
        if not rows:
            rows = '<tr><td colspan="2">Записів немає.</td></tr>'
        header = "<tr><th>Email-адреса</th><th>Сервіс</th></tr>"

    return f"""<section>
  <h2>{title} ({len(results)})</h2>
  <table>
    <thead>{header}</thead>
    <tbody>{rows}</tbody>
  </table>
</section>"""


def write_html_report(
    results: list[tuple[str, str, str, ValidationResult]],
    output_path: Path,
) -> None:
    grouped = {
        status: [item for item in results if item[3].status is status]
        for status in ValidationStatus
    }
    generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    total = len(results)
    document = f"""<!doctype html>
<html lang="uk">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Звіт перевірки email-адрес</title>
  <style>
    body {{ font: 16px system-ui, sans-serif; margin: 2rem auto; max-width: 1200px; padding: 0 1rem; color: #202124; }}
    section {{ min-width: 0; margin-top: 1.5rem; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #d0d7de; padding: .6rem; text-align: left; overflow-wrap: anywhere; }}
    th {{ background: #f6f8fa; }}
    .note {{ color: #57606a; }}
  </style>
</head>
<body>
  <h1>Звіт перевірки email-адрес</h1>
  <p>Створено: {html.escape(generated_at)} · Усього адрес: {total}</p>
  <p class="note">Перевіряються лише формат адреси та наявність поштового
    маршруту домену. Це не підтверджує існування, активність чи доступність
    конкретної скриньки. Паролі до звіту не додаються.</p>
  {_section(_STATUS_TITLES[ValidationStatus.VALID], grouped[ValidationStatus.VALID], show_explanation=False)}
  {_section(_STATUS_TITLES[ValidationStatus.ERROR], grouped[ValidationStatus.ERROR])}
  {_section(_STATUS_TITLES[ValidationStatus.INVALID], grouped[ValidationStatus.INVALID], show_explanation=False)}
</body>
</html>
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(document, encoding="utf-8")


def write_text_report(
    results: list[tuple[str, str, str, ValidationResult]],
    output_path: Path,
) -> None:
    sections = []
    status_order = [ValidationStatus.VALID, ValidationStatus.ERROR, ValidationStatus.INVALID]
    for status in status_order:
        status_results = [item for item in results if item[3].status is status]
        sections.append(f"=== {_STATUS_TITLES[status].upper()} ({len(status_results)}) ===")
        if not status_results:
            sections.append("Записів немає.")
            continue
        for email, service, _password, result in status_results:
            safe_email = email.replace("\r", " ").replace("\n", " ")
            safe_service = service.replace("\r", " ").replace("\n", " ")
            if status is ValidationStatus.ERROR:
                safe_message = result.message.replace("\r", " ").replace("\n", " ")
                sections.append(
                    f"Email: {safe_email}\n"
                    f"Сервіс: {safe_service}\n"
                    f"Пояснення: {safe_message}"
                )
            else:
                sections.append(
                    f"Email: {safe_email}\n"
                    f"Сервіс: {safe_service}"
                )
        sections.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        "ЗВІТ ПЕРЕВІРКИ EMAIL-АДРЕС\n"
        "Перевіряється поштовий маршрут домену, а не вхід до скриньки.\n\n"
        + "\n".join(sections),
        encoding="utf-8",
    )


def write_valid_emails_report(
    results: list[tuple[str, str, str, ValidationResult]],
    output_path: Path,
) -> None:
    """Зберегти валідні адреси у текстовому форматі: email, пароль, сервіс."""
    valid = [
        (email, service, password)
        for email, service, password, result in results
        if result.status is ValidationStatus.VALID
    ]
    lines: list[str] = []
    for email, service, password in valid:
        safe_email = email.replace("\r", " ").replace("\n", " ")
        safe_password = password.replace("\r", " ").replace("\n", " ")
        safe_service = service.replace("\r", " ").replace("\n", " ")
        lines.append(f"Email: {safe_email}")
        lines.append(f"Password: {safe_password}")
        lines.append(f"Service: {safe_service}")
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
