import unittest
from unittest.mock import patch

from led_door.commands import LightCommand
from main import handle_new_status


class TestHandleNewStatus(unittest.TestCase):
    @patch("main.run_led_command", return_value=False)
    def test_keeps_last_command_when_led_command_fails(self, run_led_command):
        status = ([], [])
        previous_command = LightCommand.FIRE

        last_command = handle_new_status(status, previous_command, False)

        self.assertEqual(last_command, previous_command)
        run_led_command.assert_called_once_with(LightCommand.OFF)


if __name__ == "__main__":
    unittest.main()
