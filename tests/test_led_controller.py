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
        bulb.query_state.return_value = b"\x81"
        bulb_factory.return_value = bulb
        controller = LedController()

        controller.send("first")
        controller.send("second")

        bulb_factory.assert_called_once_with(LIGHT_IP, timeout=0.5)
        self.assertEqual(
            [call.args for call in apply.call_args_list],
            [(bulb, "first"), (bulb, "second")],
        )

    @patch(
        "led_door.led_controller.time.monotonic",
        side_effect=[0, 25 * 60, 25 * 60],
    )
    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply")
    def test_replaces_bulb_after_maximum_age(self, apply, bulb_factory, monotonic):
        first_bulb = Mock()
        second_bulb = Mock()
        first_bulb.query_state.return_value = b"\x81"
        second_bulb.query_state.return_value = b"\x81"
        bulb_factory.side_effect = [first_bulb, second_bulb]
        controller = LedController()

        controller.send("first")
        controller.send("second")

        self.assertEqual(bulb_factory.call_count, 2)
        first_bulb.close.assert_called_once_with()
        self.assertEqual(
            [call.args for call in apply.call_args_list],
            [(first_bulb, "first"), (second_bulb, "second")],
        )
        self.assertIs(controller._bulb, second_bulb)

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply")
    def test_zero_maximum_age_uses_a_new_bulb_for_each_command(
        self, apply, bulb_factory
    ):
        first_bulb = Mock()
        second_bulb = Mock()
        first_bulb.query_state.return_value = b"\x81"
        second_bulb.query_state.return_value = b"\x81"
        bulb_factory.side_effect = [first_bulb, second_bulb]
        controller = LedController(max_bulb_age_seconds=0)

        controller.send("first")
        controller.send("second")

        self.assertEqual(bulb_factory.call_count, 2)
        first_bulb.close.assert_called_once_with()
        self.assertEqual(
            [call.args for call in apply.call_args_list],
            [(first_bulb, "first"), (second_bulb, "second")],
        )

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply")
    def test_polls_after_command_and_stores_response(self, apply, bulb_factory):
        response = b"\x81"
        bulb = Mock()
        bulb.query_state.return_value = response
        bulb_factory.return_value = bulb
        controller = LedController()

        with self.assertLogs(level="INFO") as logs:
            controller.send("command")

        bulb.query_state.assert_called_once_with(reuse_connection=True)
        self.assertEqual(controller.last_polled_state, response)
        self.assertTrue(
            any("LED state poll received 1 bytes" in log for log in logs.output)
        )

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply")
    def test_retries_with_new_bulb_when_poll_has_no_response(self, apply, bulb_factory):
        first_bulb = Mock()
        second_bulb = Mock()
        first_bulb.query_state.return_value = b""
        second_bulb.query_state.return_value = b"\x81"
        bulb_factory.side_effect = [first_bulb, second_bulb]
        controller = LedController()

        with self.assertLogs(level="WARNING") as logs:
            controller.send("command")

        self.assertEqual(bulb_factory.call_count, 2)
        first_bulb.close.assert_called_once_with()
        self.assertEqual(controller.last_polled_state, b"\x81")
        self.assertTrue(any("poll received no response" in log for log in logs.output))

    @patch("led_door.led_controller.WifiLedBulb")
    @patch.object(LedController, "_apply", side_effect=OSError("stale connection"))
    def test_reconnects_with_new_bulb_after_socket_error(self, apply, bulb_factory):
        stale_bulb = Mock()
        reconnected_bulb = Mock()
        reconnected_bulb.query_state.return_value = b"\x81"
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
        second_bulb.query_state.return_value = b"\x81"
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
