import logging
import threading
import time

from flux_led.flux_led.device import WifiLedBulb
from flux_led.flux_led.utils import utils
from led_door.commands import LIGHT_IP, RAW_COMMANDS, LightCommand


class LedController:
    def __init__(self, max_bulb_age_seconds: float | None = 25 * 60):
        if max_bulb_age_seconds is not None and max_bulb_age_seconds < 0:
            raise ValueError("max_bulb_age_seconds must be non-negative or None")
        self._lock = threading.Lock()
        self._bulb: WifiLedBulb | None = None
        self._bulb_created_at: float | None = None
        self._max_bulb_age_seconds = max_bulb_age_seconds
        self._last_polled_state: bytes | None = None

    @property
    def last_polled_state(self) -> bytes | None:
        with self._lock:
            return self._last_polled_state

    def send(self, command) -> None:
        with self._lock:
            for attempt in range(2):  # try twice due to windows sleep
                try:
                    if self._is_bulb_expired():
                        self._discard_bulb()
                    if self._bulb is None:
                        self._bulb = WifiLedBulb(LIGHT_IP, timeout=0.5)
                        self._bulb_created_at = time.monotonic()
                    self._apply(self._bulb, command)
                    self._poll_state(self._bulb)
                    return
                except Exception:
                    self._discard_bulb()
                    if attempt == 1:
                        raise
                    logging.debug(
                        "LED command failed; reconnecting once before retry",
                        exc_info=True,
                    )

    def _is_bulb_expired(self) -> bool:
        return (
            self._bulb is not None
            and self._bulb_created_at is not None
            and self._max_bulb_age_seconds is not None
            and time.monotonic() - self._bulb_created_at >= self._max_bulb_age_seconds
        )

    def _poll_state(self, bulb: WifiLedBulb) -> None:
        self._last_polled_state = None
        try:
            response = bulb.query_state(reuse_connection=True)
        except Exception:
            logging.exception("LED state poll failed")
            raise

        self._last_polled_state = bytes(response)
        if response:
            logging.info(
                "LED state poll received %d bytes: %s",
                len(response),
                utils.raw_state_to_dec(response),
            )
            return

        logging.warning("LED state poll received no response")
        raise OSError("LED state poll received no response")

    def _discard_bulb(self) -> None:
        """
        Discard the current bulb and close its connection if it exists.
        Safety: do re-assignment first in case closing the bulb raises an exception.
        """
        bulb = self._bulb
        self._bulb = None
        self._bulb_created_at = None
        if bulb is not None:
            bulb.close()

    @staticmethod
    def _apply(bulb: WifiLedBulb, command) -> None:
        if isinstance(command, LightCommand):
            if command is LightCommand.ON:
                bulb.turnOn()
            elif command is LightCommand.OFF:
                bulb.setRgb(0, 0, 0)
            elif command in (LightCommand.FIRE, LightCommand.WATER):
                bulb.turnOn()
                pattern = RAW_COMMANDS[command.name.lower()]
                bulb._process_levels_change(bytearray.fromhex(pattern), {})
            else:
                raise ValueError(f"Unsupported light command: {command}")
            return

        light_command, color = command
        if light_command is not LightCommand.COLOR:
            raise ValueError(f"Unsupported color command: {light_command}")

        values = [int(value.strip()) for value in color.split(",")]
        if len(values) == 3:
            bulb.setRgb(*values)
        elif len(values) == 4:
            bulb.setRgbw(*values)
        elif len(values) == 5:
            bulb.setRgbw(*values[:4], w2=values[4])
        else:
            raise ValueError(f"Expected 3-5 color channels, got {len(values)}")

    def close(self) -> None:
        with self._lock:
            self._discard_bulb()


LED_CONTROLLER = LedController()


def run_led_command(command) -> bool:
    try:
        LED_CONTROLLER.send(command)
    except OSError:
        logging.warning(
            "LED command failed after reconnect retry; "
            "will retry on next status change: %s",
            command,
            exc_info=True,
        )
        return False
    except Exception:
        logging.exception("LED command failed: %s", command)
        raise
    logging.info("LED command sent: %s", command)
    return True
