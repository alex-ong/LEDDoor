import asyncio
import logging
import os
import threading
from enum import Enum
from typing import Protocol

from PIL import Image
from pystray import Icon, Menu, MenuItem

from led_door.commands import ColorCommand, LightCommand
from led_door.led_controller import LED_CONTROLLER, run_led_command
from webcam_monitor.v3_async_event_status import Status, open_status_monitor

logging.basicConfig(
    filename="logging.log",
    filemode="w",
    format="%(asctime)s.%(msecs)03d %(levelname)-8s %(message)s",
    level=logging.INFO,
    datefmt="%Y-%m-%d %H:%M:%S",
)


class TrayIcon(Protocol):
    visible: bool
    icon: object

    def stop(self) -> None: ...


WORK_MEETING_APPS = ["teams", "skype", "webex", "zoom", "chrome"]


def is_in_work_meeting(items):
    return any(item in WORK_MEETING_APPS for item in items)


def format_command(command):
    if command is None:
        return "Not sent"
    if isinstance(command, LightCommand):
        return command.name.title()
    return f"{command[0].name.title()} ({command[1]})"


def handle_new_status(status, last_command, is_force_disabled):
    webcam, mic = ([app.removesuffix(".exe") for app in apps] for apps in status)
    command = LightCommand.OFF
    if is_force_disabled:
        pass
    elif len(webcam) > 0:
        all_items = webcam + mic
        command = (
            LightCommand.FIRE if is_in_work_meeting(all_items) else LightCommand.WATER
        )
    elif len(mic) > 0:
        if is_in_work_meeting(mic):
            command = LightCommand.FIRE
        elif "discord" in mic:
            command = ColorCommand("69,0,255")
        elif "riotclientservices" in mic:
            command = ColorCommand("255, 37, 255")
        else:
            command = ColorCommand("0,0,255")

    if command != last_command:
        succeeded = run_led_command(command)
        if not succeeded:
            return last_command

    return command


class ImageEnum(Enum):
    RGBDoor = "RGBDoor.png"
    Black = "BlackDoor.png"


def create_image(image_enum: ImageEnum = ImageEnum.RGBDoor) -> Image:
    return Image.open(image_enum.value)


def open_logfile(*_):
    os.startfile(os.path.abspath("logging.log"))


class AppSignals:
    def __init__(self):
        self._lock = threading.Lock()
        self._status: Status = ([], [])
        self._force_disabled = False
        self._stopping = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._changed: asyncio.Event | None = None
        self._notification_pending = False
        self._last_signal_source = "startup"

    def attach(self, loop: asyncio.AbstractEventLoop, changed: asyncio.Event) -> None:
        with self._lock:
            self._loop = loop
            self._changed = changed

    def snapshot(self) -> tuple[Status, bool, bool, str]:
        with self._lock:
            self._notification_pending = False
            return (
                (list(self._status[0]), list(self._status[1])),
                self._force_disabled,
                self._stopping,
                self._last_signal_source,
            )

    @property
    def force_disabled(self) -> bool:
        with self._lock:
            return self._force_disabled

    def update_status(self, status: Status) -> None:
        with self._lock:
            self._status = (list(status[0]), list(status[1]))
        self._signal_change("device-status")

    def toggle_force_disabled(self, icon: TrayIcon) -> None:
        with self._lock:
            self._force_disabled = not self._force_disabled
            disabled = self._force_disabled
        logging.info(
            "Force Disable button pressed: disabled=%s",
            disabled,
        )
        icon.icon = create_image(ImageEnum.Black if disabled else ImageEnum.RGBDoor)
        self._signal_change("force-disable")

    def request_shutdown(self) -> None:
        with self._lock:
            self._stopping = True
        self._signal_change("shutdown")

    def _signal_change(self, source: str) -> None:
        with self._lock:
            self._last_signal_source = source
            loop = self._loop
            changed = self._changed
            should_notify = (
                loop is not None
                and changed is not None
                and not self._notification_pending
            )
            if should_notify:
                self._notification_pending = True
        if should_notify:
            logging.debug("State signal queued: source=%s", source)
            try:
                assert loop is not None and changed is not None
                loop.call_soon_threadsafe(changed.set)
            except RuntimeError:
                with self._lock:
                    self._notification_pending = False
                logging.exception("Event loop closed before state notification")
        else:
            logging.debug("State signal coalesced: source=%s", source)


def create_icon(signals: AppSignals) -> TrayIcon:
    return Icon(
        "LEDDoor",
        create_image(),
        menu=Menu(
            MenuItem(
                "Force Disable",
                lambda icon, _: signals.toggle_force_disabled(icon),
                checked=lambda _: signals.force_disabled,
            ),
            MenuItem("Open Log", open_logfile),
            MenuItem(
                "Close",
                lambda icon, _: close_app(icon, signals),
            ),
        ),
    )


def close_app(icon: TrayIcon, signals: AppSignals) -> None:
    signals.request_shutdown()


async def run_event_loop(icon: TrayIcon, signals: AppSignals) -> None:
    loop = asyncio.get_running_loop()
    changed = asyncio.Event()
    signals.attach(loop, changed)
    last_command = None

    try:
        async with open_status_monitor(signals.update_status):
            icon.visible = True
            changed.set()
            while True:
                await changed.wait()
                changed.clear()
                status, force_disabled, stopping, source = signals.snapshot()
                logging.info("State signal handled: source=%s", source)
                if stopping:
                    break
                last_command = await asyncio.to_thread(
                    handle_new_status,
                    status,
                    last_command,
                    force_disabled,
                )
                logging.info(
                    "Status: %s, command: %s, force_off: %s",
                    status,
                    format_command(last_command),
                    force_disabled,
                )
    finally:
        try:
            await asyncio.to_thread(run_led_command, LightCommand.OFF)
        finally:
            await asyncio.to_thread(LED_CONTROLLER.close)


def main(icon: TrayIcon, signals: AppSignals) -> None:
    try:
        asyncio.run(run_event_loop(icon, signals))
    finally:
        icon.stop()


if __name__ == "__main__":
    signals = AppSignals()
    icon = create_icon(signals)
    try:
        icon.run(lambda running_icon: main(running_icon, signals))
    except KeyboardInterrupt:
        close_app(icon, signals)
