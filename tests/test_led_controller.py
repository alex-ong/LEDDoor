import unittest
from unittest.mock import Mock, patch

from led_door.commands import LIGHT_IP, LightCommand
from led_door.led_controller import LED_CONTROLLER, LedController, run_led_command


class TestLedController(unittest.TestCase):
    def test_apply_uses_bulb_retry_policy_for_color_command(self):
        bulb = Mock()

        LedController._apply(bulb, (LightCommand.COLOR, "1, 2, 3"))

        bulb.setRgb.assert_called_once_with(1, 2, 3)

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply")
    def test_reuses_bulb_between_commands(self, apply, bulb_factory):
        bulb = Mock()
        bulb_factory.return_value = bulb
        controller = LedController()

        controller.send("first")
        controller.send("second")

        bulb_factory.assert_called_once_with(LIGHT_IP)
        self.assertEqual(
            [call.args for call in apply.call_args_list],
            [(bulb, "first"), (bulb, "second")],
        )

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply", side_effect=OSError("stale connection"))
    def test_discards_bulb_when_send_fails(self, apply, bulb_factory):
        bulb = Mock()
        bulb_factory.return_value = bulb
        controller = LedController()

        with self.assertRaisesRegex(OSError, "stale connection"):
            controller.send("command")

        bulb_factory.assert_called_once_with(LIGHT_IP)
        apply.assert_called_once_with(bulb, "command")
        bulb.close.assert_called_once_with()
        self.assertIsNone(controller._bulb)

    @patch.object(LED_CONTROLLER, "send", side_effect=OSError("device offline"))
    def test_run_led_command_reports_failure_after_bulb_retries(self, send):
        self.assertFalse(run_led_command("command"))

        send.assert_called_once_with("command")

    @patch.object(LED_CONTROLLER, "send")
    def test_run_led_command_reports_success(self, send):
        self.assertTrue(run_led_command("command"))

        send.assert_called_once_with("command")


if __name__ == "__main__":
    unittest.main()
