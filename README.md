# Email Checker

Перевіряє email-адреси з `emails/email.json`: формат адреси та наявність поштового маршруту домену (MX / A / AAAA через DNS).  
Це **не** перевірка існування чи доступності самої поштової скриньки.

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

- `email_check_report.html` — звіт (валідні / помилки / не пройшли).
- `email_check_report.txt` — той самий звіт у тексті.
- `valid_emails.txt` — тільки валідні записи для експорту, формат:

```text
Email: user@example.com
Password: password
Service: service
```

> `valid_emails.txt` містить паролі — зберігайте файл приватно.  
> HTML/текстовий звіти паролі не містять.

## Корисні параметри

```powershell
python -m application.main --file emails/email.json --report reports/report.html --text-report reports/report.txt --valid-output reports/valid_emails.txt
```

- `--file` — інший JSON-файл зі списком адрес.
- `--report` / `--text-report` / `--valid-output` — свої шляхи для файлів результату.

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

- `0` — усі адреси валідні.
- `1` — є адреси, що не пройшли перевірку.
- `2` — помилка читання файлу, DNS або створення звіту.

## Тести

```powershell
python -m unittest discover -v
```
