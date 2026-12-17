# Email Checker

Перевіряє email-адреси з JSON/TXT файлу: формат адреси та наявність поштового маршруту домену (MX / A / AAAA через DNS).  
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

Перевірити Timeweb-список (TXT, формат `email:password`):

```powershell
python -m application.main --file emails/timeweb.txt --service timeweb --check-imap --only-valid
```

## Паралельна перевірка (кілька консолей)

`emails/timeweb.txt` вже розбитий на частини в `emails/timeweb_chunks/`.

Linux/macOS:

```bash
./check_timeweb.sh 1 --check-imap --only-valid
./check_timeweb.sh 2 --check-imap --only-valid
./check_timeweb.sh 3 --check-imap --only-valid
./check_timeweb.sh 4 --check-imap --only-valid
```

Windows:

```bat
check_timeweb.bat 1 --check-imap --only-valid
check_timeweb.bat 2 --check-imap --only-valid
```

Можна відкрити кілька терміналів і запускати різні частини одночасно. Для кожної частини створюються окремі файли звітів (за назвою вхідного файлу), тому вони не перезаписують одне одного.

## Результати

Після запуску створюються файли в `reports/`:

- `*_dns_report.html` / `*_dns_report.txt` — звіт DNS/формату.
- `*_valid_emails.txt` — валідні записи (містить паролі, зберігайте приватно).
- `*_imap_report.html` — результат перевірки IMAP (`--check-imap`).
- `*_pop3_report.html` — результат перевірки POP3 (`--check-pop3`).

Для запуску без `--file` використовуються стандартні імена `email_check_report.*`.

## Корисні параметри

```powershell
python -m application.main --file emails/timeweb_chunks/timeweb_part1.txt --service timeweb --check-imap --check-pop3 --only-valid
```

- `--file` — JSON/TXT файл зі списком адрес.
- `--service` — сервіс для TXT (наприклад `timeweb`).
- `--report` / `--text-report` / `--valid-output` — свої шляхи для DNS-звіту/валідних адрес.
- `--check-imap` / `--check-pop3` — перевірка IMAP/POP3.
- `--imap-report-html`, `--pop3-report-html`, `--protocol-timeout` — налаштування протокольних звітів.
- `--only-valid` — для IMAP/POP3 брати лише записи з валідним DNS-маршрутом.
- `--offset` / `--limit` — перевіряти лише частину списку (альтернатива розбиттю на файли).
- `--report-prefix` — префікс для імен звітів (зручно при ручному паралельному запуску).

## Формати вхідних даних

### JSON
```json
[
  {
    "email": "user@example.com",
    "password": "password",
    "service": "timeweb"
  }
]
```

### TXT
```txt
user@example.com:password
```

## Коди завершення

- `0` — усе пройдено без критичних помилок.
- `1` — є записи, що не пройшли перевірку.
- `2` — помилка читання файлу, DNS, створення звіту або помилка мережі/підключення під час перевірок.

## Тести

```powershell
python -m unittest discover -v
```
