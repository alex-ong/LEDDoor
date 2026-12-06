import unittest
from unittest.mock import Mock, call, patch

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

        bulb_factory.assert_called_once_with(LIGHT_IP, timeout=0.5)
        self.assertEqual(
            [call.args for call in apply.call_args_list],
            [(bulb, "first"), (bulb, "second")],
        )

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply", side_effect=OSError("stale connection"))
    def test_reconnects_with_new_bulb_after_socket_error(self, apply, bulb_factory):
        stale_bulb = Mock()
        reconnected_bulb = Mock()
        bulb_factory.side_effect = [stale_bulb, reconnected_bulb]
        apply.side_effect = [OSError("stale connection"), None]
        controller = LedController()

        controller.send("command")

        self.assertEqual(bulb_factory.call_count, 2)
        self.assertEqual(apply.call_count, 2)
        self.assertEqual(
            bulb_factory.call_args_list,
            [
                call(LIGHT_IP, timeout=0.5),
                call(LIGHT_IP, timeout=0.5),
            ],
        )
        stale_bulb.close.assert_called_once_with()
        reconnected_bulb.close.assert_not_called()
        self.assertIs(controller._bulb, reconnected_bulb)

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply", side_effect=OSError("device offline"))
    def test_raises_after_reconnect_retry_fails(self, apply, bulb_factory):
        stale_bulb = Mock()
        reconnected_bulb = Mock()
        bulb_factory.side_effect = [stale_bulb, reconnected_bulb]
        controller = LedController()

        with self.assertRaisesRegex(OSError, "device offline"):
            controller.send("command")

        self.assertEqual(bulb_factory.call_count, 2)
        self.assertEqual(apply.call_count, 2)
        stale_bulb.close.assert_called_once_with()
        reconnected_bulb.close.assert_called_once_with()
        self.assertIsNone(controller._bulb)

    @patch.object(LED_CONTROLLER, "send", side_effect=OSError("device offline"))
    def test_run_led_command_reports_controller_failure(self, send):
        self.assertFalse(run_led_command("command"))

        send.assert_called_once_with("command")

    @patch.object(LED_CONTROLLER, "send")
    def test_run_led_command_reports_success(self, send):
        self.assertTrue(run_led_command("command"))

        send.assert_called_once_with("command")

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply", side_effect=[ValueError("first try"), None])
    def test_retries_non_socket_exceptions_once(self, apply, bulb_factory):
        first_bulb = Mock()
        second_bulb = Mock()
        bulb_factory.side_effect = [first_bulb, second_bulb]
        controller = LedController()

        controller.send("command")

        self.assertEqual(bulb_factory.call_count, 2)
        self.assertEqual(apply.call_count, 2)
        first_bulb.close.assert_called_once_with()
        second_bulb.close.assert_not_called()
        self.assertIs(controller._bulb, second_bulb)


if __name__ == "__main__":
    unittest.main()
