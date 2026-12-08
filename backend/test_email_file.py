import json
import tempfile
import unittest
from pathlib import Path

from backend.email_file import EmailRecord, load_email_records


class EmailFileTests(unittest.TestCase):
    def test_loads_email_service_and_password_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "emails.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "email": "first@example.com",
                            "password": "secret-1",
                            "service": "Beget",
                        },
                        {"email": "second@example.net", "service": "Timeweb"},
                    ]
                ),
                encoding="utf-8",
            )

            self.assertEqual(
                load_email_records(path),
                [
                    EmailRecord("first@example.com", "Beget", "secret-1"),
                    EmailRecord("second@example.net", "Timeweb", ""),
                ],
            )

    def test_rejects_records_without_an_email_string(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "emails.json"
            path.write_text(json.dumps([{"password": "ignored"}]), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "запис 1"):
                load_email_records(path)

    def test_rejects_an_empty_array(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "emails.json"
            path.write_text("[]", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "немає email-адрес"):
                load_email_records(path)


if __name__ == "__main__":
    unittest.main()
