import time
from dataclasses import dataclass
from enum import Enum


class LoginStatus(str, Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    ERROR = "ERROR"


@dataclass(frozen=True)
class LoginResult:
    status: LoginStatus
    message: str


SERVICE_LOGIN_URLS = {
    "beget": "https://mail.beget.com/",
    "timeweb": "https://mail.timeweb.ru/",
}

# Common selectors for login forms (Roundcube/generic webmail panels).
USERNAME_SELECTORS = [
    ("css selector", "input#rcmloginuser"),
    ("css selector", "input[name='user']"),
    ("css selector", "input[name='login']"),
    ("css selector", "input[name='email']"),
    ("css selector", "input[name='username']"),
    ("css selector", "input[type='email']"),
    ("css selector", "input[name='_user']"),
]
PASSWORD_SELECTORS = [
    ("css selector", "input#rcmloginpwd"),
    ("css selector", "input[name='pass']"),
    ("css selector", "input[name='password']"),
    ("css selector", "input[type='password']"),
    ("css selector", "input[name='_pass']"),
]
SUBMIT_SELECTORS = [
    ("css selector", "input#rcmloginsubmit"),
    ("css selector", "button#rcmloginsubmit"),
    ("css selector", "button[type='submit']"),
    ("css selector", "input[type='submit']"),
    ("css selector", "button.login-submit"),
]

AUTH_FAILURE_MARKERS = (
    "invalid",
    "incorrect",
    "failed",
    "ошиб",
    "невер",
    "не удалось",
    "authentication",
    "login failed",
    "wrong password",
    "denied",
    "forbidden",
)


def _get_driver(headless: bool = True, timeout: int = 20):
    """Create a Selenium Chrome driver. Imports selenium lazily."""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options as ChromeOptions
    except Exception as e:
        raise RuntimeError(
            "Selenium не встановлено. Встановіть: pip install selenium"
        ) from e

    options = ChromeOptions()
    if headless:
        # Use new headless mode when available.
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1366,900")
    options.add_argument("--lang=uk-UA")
    options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    # Reduce automation fingerprints a bit.
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(timeout)
    driver.implicitly_wait(2)
    return driver


def _find_first(driver, selectors):
    from selenium.common.exceptions import NoSuchElementException

    for by, value in selectors:
        try:
            el = driver.find_element(by, value)
            if el.is_displayed():
                return el
        except NoSuchElementException:
            continue
        except Exception:
            continue
    # Fallback: return first match even if not "displayed" per selenium
    for by, value in selectors:
        try:
            return driver.find_element(by, value)
        except Exception:
            continue
    return None


def _page_indicates_failure(driver) -> str | None:
    """Return failure text if page shows auth failure, else None."""
    # Look for common visible error elements first.
    try:
        from selenium.webdriver.common.by import By

        candidates = driver.find_elements(
            By.CSS_SELECTOR,
            ".error, .alert-danger, .alert-error, .message.error, .login-error, "
            "#login-form .error, .rc-message, .messagelist .error, [role='alert']",
        )
        for el in candidates:
            try:
                text = (el.text or "").strip()
            except Exception:
                continue
            if text:
                lowered = text.lower()
                if any(marker in lowered for marker in AUTH_FAILURE_MARKERS):
                    return text[:300]
    except Exception:
        pass
    return None


def _page_indicates_success(driver, login_url: str) -> bool:
    try:
        current = (driver.current_url or "").lower()
    except Exception:
        current = ""
    login_lower = (login_url or "").lower()

    # If we navigated away from login URL, that's a good sign.
    if current and login_lower:
        login_base = login_lower.split("?")[0].rstrip("/")
        current_base = current.split("?")[0].rstrip("/")
        if current_base and login_base and current_base != login_base:
            # but make sure it's not an error redirect back to same login
            if "login" not in current_base.rsplit("/", 1)[-1]:
                return True

    # Look for common post-login elements.
    try:
        from selenium.webdriver.common.by import By

        success_selectors = [
            "#rcmbtnlogout",
            "a.logout",
            "a[href*='logout']",
            ".mailbox-list",
            "#mailboxlist",
            ".user-name",
            ".username",
            ".logout",
            "button[aria-label*='Logout']",
            "#mainscreen",
        ]
        for sel in success_selectors:
            try:
                el = driver.find_element(By.CSS_SELECTOR, sel)
                if el.is_displayed():
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def check_login_with_selenium(
    email: str,
    password: str,
    service: str,
    *,
    timeout: int = 25,
    headless: bool = True,
    driver=None,
) -> LoginResult:
    """
    Attempt to log in to the service webmail using Selenium.

    Returns LoginResult indicating whether the password appears current.
    """
    service_key = (service or "").strip().lower()
    login_url = SERVICE_LOGIN_URLS.get(service_key)
    if not login_url:
        return LoginResult(
            LoginStatus.ERROR,
            f"Невідомий сервіс '{service}': немає налаштованої сторінки входу.",
        )

    if not password:
        return LoginResult(LoginStatus.FAILED, "Пароль порожній.")

    own_driver = driver is None
    try:
        if own_driver:
            driver = _get_driver(headless=headless, timeout=timeout)
    except Exception as e:
        return LoginResult(LoginStatus.ERROR, f"Не вдалося запустити браузер: {e}")

    try:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.common.exceptions import TimeoutException

        driver.get(login_url)

        # Wait for a password field to appear.
        try:
            WebDriverWait(driver, timeout).until(
                lambda d: _find_first(d, PASSWORD_SELECTORS) is not None
            )
        except TimeoutException:
            return LoginResult(
                LoginStatus.ERROR,
                f"Сторінка входу не завантажилась або форма не знайдена: {login_url}",
            )

        user_el = _find_first(driver, USERNAME_SELECTORS)
        pass_el = _find_first(driver, PASSWORD_SELECTORS)
        if pass_el is None:
            return LoginResult(
                LoginStatus.ERROR,
                f"Не знайдено поле пароля на сторінці: {login_url}",
            )

        if user_el is not None:
            try:
                user_el.clear()
            except Exception:
                pass
            user_el.send_keys(email)

        try:
            pass_el.clear()
        except Exception:
            pass
        pass_el.send_keys(password)

        submit_el = _find_first(driver, SUBMIT_SELECTORS)
        if submit_el is not None:
            submit_el.click()
        else:
            pass_el.submit()

        # Wait for either navigation/success indicator or an error indicator.
        end_time = time.time() + timeout
        while time.time() < end_time:
            time.sleep(1)
            # Check explicit failure
            failure = _page_indicates_failure(driver)
            if failure:
                return LoginResult(
                    LoginStatus.FAILED,
                    f"Вхід не виконано: {failure}",
                )
            # Check success
            if _page_indicates_success(driver, login_url):
                return LoginResult(
                    LoginStatus.SUCCESS,
                    "Вхід виконано успішно (пароль актуальний).",
                )

            # Heuristic: navigated away from login URL and no error detected.
            try:
                current = (driver.current_url or "").lower()
            except Exception:
                current = ""
            login_base = login_url.lower().split("?")[0].rstrip("/")
            current_base = current.split("?")[0].rstrip("/") if current else ""
            if current_base and current_base != login_base:
                time.sleep(1)
                failure = _page_indicates_failure(driver)
                if failure:
                    return LoginResult(LoginStatus.FAILED, f"Вхід не виконано: {failure}")
                return LoginResult(
                    LoginStatus.SUCCESS,
                    "Вхід виконано успішно (пароль актуальний).",
                )

        # Timeout: determine based on page state.
        failure = _page_indicates_failure(driver)
        if failure:
            return LoginResult(LoginStatus.FAILED, f"Вхід не виконано: {failure}")
        if _page_indicates_success(driver, login_url):
            return LoginResult(LoginStatus.SUCCESS, "Вхід виконано успішно (пароль актуальний).")

        # If we're still on login page with password field visible, likely failed.
        pass_el_after = _find_first(driver, PASSWORD_SELECTORS)
        if pass_el_after is not None:
            try:
                body_text = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
            except Exception:
                body_text = ""
            if any(m in body_text for m in AUTH_FAILURE_MARKERS):
                return LoginResult(
                    LoginStatus.FAILED,
                    "Вхід не виконано: невірний логін або пароль.",
                )
            return LoginResult(
                LoginStatus.ERROR,
                "Не вдалося підтвердити вхід: після спроби логіну форма входу все ще відображається.",
            )

        return LoginResult(
            LoginStatus.ERROR,
            "Не вдалося однозначно визначити результат входу (таймаут).",
        )

    except Exception as e:
        return LoginResult(LoginStatus.ERROR, f"Помилка під час перевірки входу: {e}")
    finally:
        if own_driver:
            try:
                driver.quit()
            except Exception:
                pass


def check_account_login(
    email: str,
    password: str,
    service: str,
    *,
    timeout: int = 25,
    headless: bool = True,
) -> LoginResult:
    """Public wrapper for checking a single account login."""
    return check_login_with_selenium(
        email=email,
        password=password,
        service=service,
        timeout=timeout,
        headless=headless,
    )
