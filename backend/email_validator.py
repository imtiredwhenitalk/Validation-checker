import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache


_MAILRU_DOMAIN = "mail.ru"
_LOCAL_PART_CHARACTERS = frozenset(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
    ".!#$%&'*+/=?^_`{|}~-"
)
_DNS_OVER_HTTPS_URL = "https://cloudflare-dns.com/dns-query"


@lru_cache(maxsize=1)
def _create_ssl_context() -> ssl.SSLContext:
    """Створити контекст TLS із системними кореневими сертифікатами Windows."""
    context = ssl.create_default_context()
    if os.name == "nt":
        for certificate, encoding, trust in ssl.enum_certificates("ROOT"):
            if encoding == "x509_asn" and trust:
                context.load_verify_locations(
                    cadata=ssl.DER_cert_to_PEM_cert(certificate)
                )
    return context


class ValidationStatus(str, Enum):
    VALID = "VALID"
    INVALID = "INVALID"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ValidationResult:
    status: ValidationStatus
    message: str


class DnsLookupError(Exception):
    """Помилка, коли DNS-запит не повернув достовірного результату."""


def _valid_domain(domain: str) -> bool:
    try:
        ascii_domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        return False

    if len(ascii_domain) > 253 or "." not in ascii_domain:
        return False

    labels = ascii_domain.split(".")
    return all(
        0 < len(label) <= 63
        and label[0].isalnum()
        and label[-1].isalnum()
        and all(character.isalnum() or character == "-" for character in label)
        for label in labels
    )


def is_valid_email_address(email: str) -> bool:
    """Перевірити базовий формат email-адреси та домену."""
    address = email.strip()
    if not address or len(address) > 254 or address.count("@") != 1:
        return False

    local_part, domain = address.rsplit("@", 1)
    if not local_part or len(local_part) > 64:
        return False
    if local_part.startswith(".") or local_part.endswith(".") or ".." in local_part:
        return False

    if not all(character in _LOCAL_PART_CHARACTERS for character in local_part):
        return False
    if not _valid_domain(domain):
        return False
    return len(local_part) + 1 + len(domain.encode("idna")) <= 254


def is_mailru_address(email: str) -> bool:
    """Перевірити формат адреси та вимагати домен mail.ru."""
    if not is_valid_email_address(email):
        return False
    return email.strip().rsplit("@", 1)[1].casefold() == _MAILRU_DOMAIN


def _dns_answers(domain: str, record_type: str, timeout: float) -> tuple[int, list]:
    query = urllib.parse.urlencode({"name": domain, "type": record_type})
    request = urllib.request.Request(
        f"{_DNS_OVER_HTTPS_URL}?{query}",
        headers={"Accept": "application/dns-json"},
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=timeout,
            context=_create_ssl_context(),
        ) as response:
            payload = json.load(response)
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
    ) as error:
        raise DnsLookupError(f"Помилка DNS-запиту: {error}") from error

    if not isinstance(payload, dict) or not isinstance(payload.get("Status"), int):
        raise DnsLookupError("DNS-сервер повернув неочікувану відповідь.")

    dns_status = payload["Status"]
    if dns_status not in (0, 3):
        raise DnsLookupError(f"DNS-сервер повернув статус {dns_status}.")

    answers = payload.get("Answer", [])
    if not isinstance(answers, list):
        raise DnsLookupError("DNS-сервер повернув некоректний список відповідей.")
    return dns_status, answers


def domain_has_mx_record(domain: str, timeout: float = 5.0) -> bool:
    """Перевірити наявність MX-запису домену."""
    status, answers = _dns_answers(domain, "MX", timeout)
    return status == 0 and any(
        isinstance(answer, dict) and answer.get("type") == 15
        for answer in answers
    )


def domain_can_receive_email(domain: str, timeout: float = 5.0) -> bool:
    """Перевірити MX-записи, а за їх відсутності — резервні записи A/AAAA."""
    status, answers = _dns_answers(domain, "MX", timeout)
    if status == 3:
        return False
    if any(isinstance(answer, dict) and answer.get("type") == 15 for answer in answers):
        return True

    for record_type, answer_type in (("A", 1), ("AAAA", 28)):
        status, answers = _dns_answers(domain, record_type, timeout)
        if status == 0 and any(
            isinstance(answer, dict) and answer.get("type") == answer_type
            for answer in answers
        ):
            return True
    return False


def mailru_has_mx_record(timeout: float = 5.0) -> bool:
    """Знайти явні MX-записи домену mail.ru."""
    return domain_has_mx_record(_MAILRU_DOMAIN, timeout)


def check_email(
    email: str,
    domain_cache: dict[str, ValidationResult] | None = None,
) -> ValidationResult:
    if not is_valid_email_address(email):
        return ValidationResult(
            ValidationStatus.INVALID,
            "Некоректний формат email-адреси.",
        )

    domain = email.strip().rsplit("@", 1)[1].encode("idna").decode("ascii").lower()
    if domain_cache is not None and domain in domain_cache:
        return domain_cache[domain]

    try:
        has_mail_route = domain_can_receive_email(domain)
    except DnsLookupError as error:
        result = ValidationResult(ValidationStatus.ERROR, str(error))
    else:
        if has_mail_route:
            result = ValidationResult(
                ValidationStatus.VALID,
                "Формат адреси коректний, домен має поштовий маршрут. "
                "Це не підтверджує існування чи активність конкретної скриньки.",
            )
        else:
            result = ValidationResult(
                ValidationStatus.INVALID,
                "Для домену не знайдено поштового маршруту MX, A або AAAA.",
            )

    if domain_cache is not None:
        domain_cache[domain] = result
    return result


def check_mailru_email(email: str) -> ValidationResult:
    """Перевірити адресу mail.ru."""
    if not is_mailru_address(email):
        return ValidationResult(
            ValidationStatus.INVALID,
            "Очікується адреса на кшталт name@mail.ru.",
        )
    return check_email(email)
