"""Локални тестове на имената и договора за запис, без PostgreSQL."""

import unittest
from unittest.mock import Mock

from domain.username import UsernameUnavailable, normalize_name, reserve_username

NAMES = ("Христо", "Кирилов", "Христов")


class UsernameTests(unittest.TestCase):
    def test_example(self):
        insert = Mock(return_value=True)
        result = reserve_username(*NAMES, insert, draw=lambda size: 2212)
        self.assertEqual(result, "hrh2212")
        insert.assert_called_once_with("hrh2212")

    def test_zero_padding_and_compound_initials(self):
        result = reserve_username(
            "Жана", "Щерева", "Юлиева", lambda _: True, draw=lambda size: 7
        )
        self.assertEqual(result, "zay0007")

    def test_nfc_compound_and_latin(self):
        self.assertEqual(normalize_name("  E\u0301va   Мария  "), "Éva Мария")
        result = reserve_username(
            " E\u0301va-Мария ",
            "И\u0306орданова",
            "O’Neil",
            lambda _: True,
            draw=lambda size: 0,
        )
        self.assertEqual(result, "evo0000")

    def test_public_prefix(self):
        for first, last, expected in [
            ("Щелян", "Шопов", "ses"),
            ("А-Б", "Иванов", "abi"),
            ("A", "Smith", "aas"),
            ("Яна", "Петрова", "ynp"),
        ]:
            for middle in ("Иванов", "Петров"):
                with self.subTest(first=first, middle=middle):
                    self.assertEqual(
                        reserve_username(
                            first, middle, last, lambda _: True, draw=lambda _: 5
                        ),
                        expected + "0005",
                    )

    def test_names_required(self):
        for index in range(3):
            values = list(NAMES)
            values[index] = "   "
            with self.subTest(field=index), self.assertRaises(ValueError):
                reserve_username(*values, lambda _: True)

    def test_invalid_input_never_reaches_db(self):
        insert = Mock()
        for bad in [
            "12",
            "Иван7",
            "Ив@н",
            "И\nван",
            "-Иван",
            "Иван--Петър",
            "Мария’",
            "🙂",
        ]:
            with self.subTest(name=bad), self.assertRaises(ValueError):
                reserve_username(bad, *NAMES[1:], insert)
        insert.assert_not_called()

    def test_collision_retries(self):
        insert = Mock(side_effect=[False, True])
        indices = iter([2212, 3462])
        result = reserve_username(*NAMES, insert, draw=lambda size: next(indices))
        self.assertEqual(result, "hrh3462")
        self.assertEqual(
            [call.args[0] for call in insert.call_args_list], ["hrh2212", "hrh3462"]
        )

    def test_unrelated_error_propagates(self):
        insert = Mock(side_effect=RuntimeError("users_email_key"))
        with self.assertRaisesRegex(RuntimeError, "users_email_key"):
            reserve_username(*NAMES, insert)
        self.assertEqual(insert.call_count, 1)

    def test_no_result_is_not_a_collision(self):
        with self.assertRaises(TypeError):
            reserve_username(*NAMES, lambda _: None)

    def test_bounded_distinct_attempts(self):
        insert = Mock(return_value=False)
        with self.assertRaises(UsernameUnavailable):
            reserve_username(*NAMES, insert, draw=lambda size: 0)
        tried = {call.args[0] for call in insert.call_args_list}
        self.assertEqual(insert.call_count, 16)
        self.assertEqual(len(tried), 16)


if __name__ == "__main__":
    unittest.main()
