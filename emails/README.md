# emails

Підтримувані формати:

## JSON
```json
[
  {
    "email": "user@example.com",
    "password": "password123",
    "service": "timeweb"
  }
]
```

## TXT (один запис на рядок)
```txt
user@example.com:password123
```

Для TXT сервіс можна передати через `--service timeweb` або назвати файл так, щоб у назві було `timeweb` (наприклад `timeweb.txt`).

## Timeweb
- Повний список: `timeweb.txt`
- Розбиті частини для паралельної перевірки: `timeweb_chunks/timeweb_part1.txt` ... `timeweb_part4.txt`
