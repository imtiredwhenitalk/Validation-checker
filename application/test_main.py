import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from application.main import main
from backend.email_validator import ValidationResult, ValidationStatus


class MainTests(unittest.TestCase):
    @patch("application.main.check_email")
    def test_file_mode_writes_reports_and_valid_export(self, check_email) -> None:
        check_email.side_effect = [
            ValidationResult(ValidationStatus.VALID, "Поштовий маршрут знайдено."),
            ValidationResult(ValidationStatus.INVALID, "Маршрут не знайдено."),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "emails.json"
            report_path = Path(directory) / "report.html"
            text_report_path = Path(directory) / "report.txt"
            valid_output_path = Path(directory) / "valid.txt"
            path.write_text(
                json.dumps(
                    [
                        {
                            "email": "<first>@example.com",
                            "password": "do-not-print",
                            "service": "Beget",
                        },
                        {
                            "email": "second@example.net",
                            "password": "also-private",
                            "service": "Timeweb",
                        },
                    ]
                ),
                encoding="utf-8",
            )
            output = io.StringIO()
            with patch.object(
                sys,
                "argv",
                [
                    "application.main",
                    "--file",
                    str(path),
                    "--report",
                    str(report_path),
                    "--text-report",
                    str(text_report_path),
                    "--valid-output",
                    str(valid_output_path),
                ],
            ):
                with contextlib.redirect_stdout(output):
                    exit_code = main()
            report = report_path.read_text(encoding="utf-8")
            text_report = text_report_path.read_text(encoding="utf-8")
            valid_output = valid_output_path.read_text(encoding="utf-8")

        self.assertEqual(exit_code, 1)
        self.assertEqual(check_email.call_count, 2)
        self.assertIn(
            "Підсумок: 1 успішно, 1 не пройшли перевірку, 0 помилок",
            output.getvalue(),
        )
        self.assertNotIn("do-not-print", output.getvalue())
        self.assertNotIn("also-private", output.getvalue())
        self.assertIn("&lt;first&gt;@example.com", report)
        self.assertIn("<th>Сервіс</th>", report)
        self.assertIn("<td>Beget</td>", report)
        self.assertIn("<td>Timeweb</td>", report)
        self.assertIn("<h2>Поштовий маршрут знайдено (1)</h2>", report)
        self.assertIn("<h2>Перевірку не пройдено (1)</h2>", report)
        self.assertNotIn("<first>", report)
        self.assertIn("Звіт перевірки email-адрес", report)
        self.assertNotIn("do-not-print", report)
        self.assertNotIn("also-private", report)
        valid_section, remaining_text = text_report.split(
            "=== ПОМИЛКИ ПЕРЕВІРКИ", 1
        )
        _errors_section, invalid_section = remaining_text.split(
            "=== ПЕРЕВІРКУ НЕ ПРОЙДЕНО", 1
        )
        self.assertIn("<first>@example.com", valid_section)
        self.assertNotIn("second@example.net", valid_section)
        self.assertIn("second@example.net", invalid_section)
        self.assertNotIn("Пояснення:", invalid_section)
        self.assertNotIn("do-not-print", text_report)
        self.assertNotIn("also-private", text_report)

        self.assertIn("Email: <first>@example.com", valid_output)
        self.assertIn("Password: do-not-print", valid_output)
        self.assertIn("Service: Beget", valid_output)
        self.assertNotIn("second@example.net", valid_output)
        self.assertNotIn("also-private", valid_output)

    @patch("application.main.write_valid_emails_report")
    @patch("application.main.write_text_report")
    @patch("application.main.write_html_report")
    @patch(
        "application.main.check_email",
        return_value=ValidationResult(
            ValidationStatus.INVALID,
            "Некоректний формат email-адреси.",
        ),
    )
    def test_default_report_path_is_in_reports_folder(
        self,
        check_email,
        write_html,
        write_text,
        write_valid,
    ) -> None:
        with patch.object(sys, "argv", ["application.main", "invalid"]):
            with contextlib.redirect_stdout(io.StringIO()):
                exit_code = main()

        self.assertEqual(exit_code, 1)
        reports_dir = Path(__file__).resolve().parents[1] / "reports"
        self.assertEqual(
            write_html.call_args.args[1],
            reports_dir / "email_check_report.html",
        )
        self.assertEqual(
            write_text.call_args.args[1],
            reports_dir / "email_check_report.txt",
        )
        self.assertEqual(
            write_valid.call_args.args[1],
            reports_dir / "valid_emails.txt",
        )


if __name__ == "__main__":
    unittest.main()
