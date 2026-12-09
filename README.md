# Email Checker

Перевіряє email-адреси з `emails/email.json`: формат адреси та наявність поштового маршруту домену (MX / A / AAAA через DNS).  
Це **не** перевірка існування чи доступності самої поштової скриньки.

Додатково може перевіряти актуальність пароля через IMAP/POP3 (SSL).

## Запуск

```powershell
python -m application.main
```

Перевірити один email:

```powershell
python -m application.main name@example.com
```

## Результати

Після запуску створюються файли в `reports/`:

- `email_check_report.html` — звіт DNS/формату (валідні / помилки / не пройшли).
- `email_check_report.txt` — той самий звіт у тексті.
- `valid_emails.txt` — тільки валідні записи для експорту (містить паролі, зберігайте приватно).

Додаткові HTML-звіти (лише HTML, текстові `.txt` для цих перевірок не створюються):

- `imap_check_report.html` — результат перевірки IMAP (`--check-imap`).
- `pop3_check_report.html` — результат перевірки POP3 (`--check-pop3`).

## Корисні параметри

```powershell
python -m application.main --file emails/email.json --report reports/report.html --text-report reports/report.txt --valid-output reports/valid.txt --check-imap --check-pop3
```

- `--file` — інший JSON-файл зі списком адрес.
- `--report` / `--text-report` / `--valid-output` — свої шляхи для файлів DNS-звіту/валідних адрес.
- `--check-imap` / `--check-pop3` — перевірка IMAP/POP3. Додатково: `--imap-report-html`, `--pop3-report-html`, `--protocol-timeout`.
- `--only-valid` — для перевірок IMAP/POP3 брати лише записи з валідним DNS-маршрутом.

## Формат вхідного JSON

```json
[
  {
    "email": "user@example.com",
    "password": "password",
    "service": "service"
  }
]
```

## Коди завершення

- `0` — усе пройдено без критичних помилок.
- `1` — є записи, що не пройшли перевірку.
- `2` — помилка читання файлу, DNS, створення звіту або помилка мережі/підключення під час перевірок.

## Тести

```powershell
python -m unittest discover -v
```
