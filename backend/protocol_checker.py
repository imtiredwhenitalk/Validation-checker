import imaplib
import poplib
import socket
import ssl
from dataclasses import dataclass
from enum import Enum


class MailProtocolStatus(str, Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    ERROR = "ERROR"


@dataclass(frozen=True)
class MailProtocolResult:
    status: MailProtocolStatus
    message: str


# (host, port) candidates per service. Tried in order.
IMAP_SETTINGS: dict[str, list[tuple[str, int]]] = {
    "beget": [("imap.beget.com", 993)],
    "timeweb": [("imap.timeweb.ru", 993)],
}

POP3_SETTINGS: dict[str, list[tuple[str, int]]] = {
    "beget": [("pop3.beget.com", 995)],
    "timeweb": [("pop3.timeweb.ru", 995)],
}

AUTH_FAILURE_MARKERS = (
    "auth",
    "login",
    "invalid",
    "incorrect",
    "password",
    "credentials",
    "denied",
    "fail",
    "????",
    "?????",
)


def _is_auth_failure(message: str) -> bool:
    lowered = (message or "").lower()
    return any(marker in lowered for marker in AUTH_FAILURE_MARKERS)


def _normalize_service(service: str) -> str:
    return (service or "").strip().lower()


def _check_imap_candidate(
    email: str, password: str, host: str, port: int, timeout: int
) -> MailProtocolResult:
    context = ssl.create_default_context()
    client = None
    try:
        client = imaplib.IMAP4_SSL(host=host, port=port, timeout=timeout, ssl_context=context)
        typ, data = client.login(email, password)
        if str(typ).upper() == "OK":
            try:
                client.logout()
            except Exception:
                pass
            return MailProtocolResult(
                MailProtocolStatus.SUCCESS,
                f"Вхід успішний. Пароль підходить (IMAP {host}:{port}).",
            )
        detail = ""
        if data:
            try:
                detail = data[0].decode("utf-8", errors="replace") if isinstance(data[0], (bytes, bytearray)) else str(data[0])
            except Exception:
                detail = str(data)
        msg = f"Не вдалося увійти (IMAP {host}:{port}). {detail}".strip()
        if _is_auth_failure(msg):
            return MailProtocolResult(MailProtocolStatus.FAILED, f"Неправильний логін або пароль (IMAP {host}:{port}). {detail}".strip())
        return MailProtocolResult(MailProtocolStatus.ERROR, msg)
    except imaplib.IMAP4.error as e:
        text = str(e).lower()
        msg = f"Помилка IMAP-авторизації ({host}:{port}): {e}"
        if "socket" in text or "timed" in text:
            return MailProtocolResult(MailProtocolStatus.ERROR, f"Таймаут/мережна помилка IMAP ({host}:{port}): {e}")
        return MailProtocolResult(MailProtocolStatus.FAILED, f"Неправильний логін або пароль (IMAP {host}:{port}).")
    except (socket.timeout, TimeoutError) as e:
        return MailProtocolResult(MailProtocolStatus.ERROR, f"Таймаут підключення IMAP ({host}:{port}): {e}")
    except (ssl.SSLError, OSError, socket.gaierror) as e:
        return MailProtocolResult(MailProtocolStatus.ERROR, f"Помилка з'єднання IMAP ({host}:{port}): {e}")
    except Exception as e:
        return MailProtocolResult(MailProtocolStatus.ERROR, f"Невідома помилка IMAP ({host}:{port}): {e}")
    finally:
        if client is not None:
            try:
                client.shutdown()
            except Exception:
                pass
    return MailProtocolResult(MailProtocolStatus.ERROR, f"IMAP: невідомий результат ({host}:{port}).")


def _check_pop3_candidate(
    email: str, password: str, host: str, port: int, timeout: int
) -> MailProtocolResult:
    context = ssl.create_default_context()
    client = None
    try:
        client = poplib.POP3_SSL(host=host, port=port, timeout=timeout, context=context)
        client.user(email)
        client.pass_(password)
        try:
            client.quit()
        except Exception:
            pass
        return MailProtocolResult(
            MailProtocolStatus.SUCCESS,
            f"Вхід успішний. Пароль підходить (POP3 {host}:{port}).",
        )
    except poplib.error_proto as e:
        text = str(e).lower()
        if "timed" in text or "socket" in text:
            return MailProtocolResult(MailProtocolStatus.ERROR, f"Таймаут/мережна помилка POP3 ({host}:{port}): {e}")
        # Most POP3 -ERR on PASS are auth failures.
        if _is_auth_failure(text) or "-err" in text or "auth" in text or "login" in text or "pass" in text:
            return MailProtocolResult(MailProtocolStatus.FAILED, f"Неправильний логін або пароль (POP3 {host}:{port}).")
        return MailProtocolResult(MailProtocolStatus.ERROR, f"Помилка POP3 ({host}:{port}): {e}")
    except (socket.timeout, TimeoutError) as e:
        return MailProtocolResult(MailProtocolStatus.ERROR, f"Таймаут підключення POP3 ({host}:{port}): {e}")
    except (ssl.SSLError, OSError, socket.gaierror) as e:
        return MailProtocolResult(MailProtocolStatus.ERROR, f"Помилка з'єднання POP3 ({host}:{port}): {e}")
    except Exception as e:
        return MailProtocolResult(MailProtocolStatus.ERROR, f"Невідома помилка POP3 ({host}:{port}): {e}")
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
    return MailProtocolResult(MailProtocolStatus.ERROR, f"POP3: невідомий результат ({host}:{port}).")


def _check_candidates(
    email: str,
    password: str,
    service: str,
    settings: dict[str, list[tuple[str, int]]],
    checker,
    protocol_name: str,
    timeout: int,
) -> MailProtocolResult:
    service_key = _normalize_service(service)
    candidates = settings.get(service_key)
    if not candidates:
        return MailProtocolResult(
            MailProtocolStatus.ERROR,
            f"Невідомий сервіс '{service}': немає налаштованого {protocol_name}-хоста.",
        )
    if not password:
        return MailProtocolResult(MailProtocolStatus.FAILED, "Пароль порожній (перевірка неможлива).")

    last_error: MailProtocolResult | None = None
    for host, port in candidates:
        result = checker(email, password, host, port, timeout)
        if result.status == MailProtocolStatus.SUCCESS:
            return result
        if result.status == MailProtocolStatus.FAILED:
            # Auth failure is definitive; don't try other hosts.
            return result
        last_error = result
        # On ERROR (connection/timeout) try next candidate.

    return last_error or MailProtocolResult(
        MailProtocolStatus.ERROR,
        f"{protocol_name}: не вдалося виконати перевірку.",
    )


def check_imap_login(
    email: str,
    password: str,
    service: str,
    *,
    timeout: int = 20,
) -> MailProtocolResult:
    """Check mailbox credentials via IMAP SSL."""
    return _check_candidates(
        email=email,
        password=password,
        service=service,
        settings=IMAP_SETTINGS,
        checker=_check_imap_candidate,
        protocol_name="IMAP",
        timeout=timeout,
    )


def check_pop3_login(
    email: str,
    password: str,
    service: str,
    *,
    timeout: int = 20,
) -> MailProtocolResult:
    """Check mailbox credentials via POP3 SSL."""
    return _check_candidates(
        email=email,
        password=password,
        service=service,
        settings=POP3_SETTINGS,
        checker=_check_pop3_candidate,
        protocol_name="POP3",
        timeout=timeout,
    )
