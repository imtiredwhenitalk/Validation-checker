import io
import json
import urllib.error
import unittest
from unittest.mock import patch

from backend.email_validator import (
    ValidationStatus,
    check_email,
    check_mailru_email,
    domain_can_receive_email,
    domain_has_mx_record,
    is_mailru_address,
    is_valid_email_address,
)


class EmailAddressTests(unittest.TestCase):
    def test_accepts_mailru_address_case_insensitively(self) -> None:
        self.assertTrue(is_mailru_address("  User.Name+tag@MAIL.RU "))

    def test_accepts_addresses_from_other_domains(self) -> None:
        self.assertTrue(is_valid_email_address("user+tag@sub.example.com"))

    def test_rejects_malformed_addresses_and_invalid_domains(self) -> None:
        for address in (
            "name@@mail.ru",
            ".name@mail.ru",
            "name..surname@mail.ru",
            "name.@mail.ru",
            "name@-invalid.example",
            "name@example-.com",
            "name@example..com",
        ):
            with self.subTest(address=address):
                self.assertFalse(is_valid_email_address(address))

    @patch("backend.email_validator.urllib.request.urlopen")
    def test_invalid_address_does_not_make_dns_request(self, urlopen) -> None:
        result = check_email("name@@example.com")

        self.assertEqual(result.status, ValidationStatus.INVALID)
        urlopen.assert_not_called()


class MailExchangeTests(unittest.TestCase):
    @patch("backend.email_validator.urllib.request.urlopen")
    def test_detects_explicit_mx_record(self, urlopen) -> None:
        response = io.BytesIO(
            json.dumps(
                {"Status": 0, "Answer": [{"type": 15, "data": "10 mx.example.com"}]}
            ).encode()
        )
        urlopen.return_value = response

        self.assertTrue(domain_has_mx_record("example.com"))

    @patch("backend.email_validator.urllib.request.urlopen")
    def test_accepts_a_record_when_mx_is_absent(self, urlopen) -> None:
        mx_response = io.BytesIO(json.dumps({"Status": 0, "Answer": []}).encode())
        a_response = io.BytesIO(
            json.dumps({"Status": 0, "Answer": [{"type": 1, "data": "192.0.2.1"}]}).encode()
        )
        urlopen.side_effect = [mx_response, a_response]

        self.assertTrue(domain_can_receive_email("example.com"))
        self.assertEqual(urlopen.call_count, 2)

    @patch("backend.email_validator.urllib.request.urlopen")
    def test_reports_no_route_when_mx_a_and_aaaa_are_absent(self, urlopen) -> None:
        urlopen.side_effect = [
            io.BytesIO(json.dumps({"Status": 0, "Answer": []}).encode())
            for _ in range(3)
        ]

        self.assertFalse(domain_can_receive_email("example.com"))
        self.assertEqual(urlopen.call_count, 3)

    @patch("backend.email_validator.urllib.request.urlopen")
    def test_dns_failure_is_not_reported_as_invalid_mailbox(self, urlopen) -> None:
        urlopen.side_effect = urllib.error.URLError("offline")

        result = check_email("name@example.com")

        self.assertEqual(result.status, ValidationStatus.ERROR)

    @patch("backend.email_validator.domain_can_receive_email", return_value=True)
    def test_caches_domain_lookups_for_a_batch(self, lookup) -> None:
        cache = {}

        first = check_email("first@example.com", cache)
        second = check_email("second@example.com", cache)

        self.assertEqual(first.status, ValidationStatus.VALID)
        self.assertEqual(second.status, ValidationStatus.VALID)
        lookup.assert_called_once_with("example.com")


if __name__ == "__main__":
    unittest.main()
