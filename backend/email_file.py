import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EmailRecord:
    email: str
    service: str
    password: str = ""


def load_email_records(path: Path) -> list[EmailRecord]:
    """Завантажити адреси, паролі та назви сервісів із JSON."""
    try:
        with path.open(encoding="utf-8") as file:
            records = json.load(file)
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: некоректний JSON: {error}") from error

    if not isinstance(records, list):
        raise ValueError(f"{path}: очікується JSON-масив.")
    if not records:
        raise ValueError(f"{path}: у JSON-масиві немає email-адрес.")

    email_records = []
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict) or not isinstance(record.get("email"), str):
            raise ValueError(
                f"{path}: запис {index} має містити email-адресу у вигляді тексту."
            )
        service = record.get("service", "Не вказано")
        if not isinstance(service, str) or not service.strip():
            raise ValueError(
                f"{path}: поле service у записі {index} має бути непорожнім текстом."
            )
        password = record.get("password", "")
        if not isinstance(password, str):
            raise ValueError(
                f"{path}: поле password у записі {index} має бути текстом."
            )
        email_records.append(
            EmailRecord(
                email=record["email"],
                service=service.strip(),
                password=password,
            )
        )
    return email_records
