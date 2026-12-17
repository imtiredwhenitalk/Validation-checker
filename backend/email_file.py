import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EmailRecord:
    email: str
    service: str
    password: str = ""


def _clean(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ").strip()


def _record_from_dict(record: dict, index: int, path: Path) -> EmailRecord:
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
    return EmailRecord(
        email=_clean(record["email"]),
        service=_clean(service),
        password=password.strip(),
    )


def _load_json_records(path: Path) -> list[EmailRecord]:
    try:
        with path.open(encoding="utf-8") as file:
            records = json.load(file)
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: некоректний JSON: {error}") from error

    if not isinstance(records, list):
        raise ValueError(f"{path}: очікується JSON-масив.")
    if not records:
        raise ValueError(f"{path}: у JSON-масиві немає email-адрес.")

    return [
        _record_from_dict(record, index, path)
        for index, record in enumerate(records, start=1)
    ]


def _split_line(line: str) -> tuple[str, str] | None:
    # Supports "email:password", "email;password", "email\tpassword"
    for sep in (":", ";", "\t"):
        if sep in line:
            left, right = line.split(sep, 1)
            return left, right
    return None


def _load_text_records(path: Path, *, default_service: str = "Не вказано") -> list[EmailRecord]:
    """
    Завантажити записи з текстового файлу.
    Підтримувані формати рядка:
      email:password
      email;password
      email<TAB>password
      email               (пароль порожній)
    Порожні рядки та рядки, що починаються з #, ігноруються.
    """
    service = (default_service or "Не вказано").strip() or "Не вказано"
    email_records: list[EmailRecord] = []
    seen: set[tuple[str, str]] = set()

    with path.open(encoding="utf-8", errors="replace") as file:
        for line_no, raw in enumerate(file, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            parts = _split_line(line)
            if parts is None:
                email = line
                password = ""
            else:
                email, password = parts

            email = _clean(email)
            password = password.strip()
            if not email:
                continue

            key = (email.lower(), password)
            if key in seen:
                continue
            seen.add(key)

            email_records.append(
                EmailRecord(email=email, service=service, password=password)
            )

    if not email_records:
        raise ValueError(f"{path}: не знайдено жодного email-запису.")
    return email_records


def load_email_records(path: Path, *, default_service: str | None = None) -> list[EmailRecord]:
    """Завантажити адреси з JSON або TXT файлу."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        records = _load_json_records(path)
        # Allow overriding service for JSON too when explicitly provided.
        if default_service:
            service = default_service.strip()
            records = [EmailRecord(r.email, service, r.password) for r in records]
        return records

    if suffix in {".txt", ".csv", ".list"}:
        # Infer service from filename like "timeweb.txt" / "timeweb_part1.txt"
        inferred = default_service
        if not inferred:
            stem = path.stem.lower()
            for known in ("timeweb", "beget"):
                if known in stem:
                    inferred = known
                    break
        return _load_text_records(path, default_service=inferred or "Не вказано")

    # Fallback: try JSON, then text
    try:
        return _load_json_records(path)
    except ValueError:
        inferred = default_service
        if not inferred:
            stem = path.stem.lower()
            for known in ("timeweb", "beget"):
                if known in stem:
                    inferred = known
                    break
        return _load_text_records(path, default_service=inferred or "Не вказано")
