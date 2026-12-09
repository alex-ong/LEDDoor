# LEDDoor
Meeting room status using LEDs

# Setup
Install Python 3.14 and [uv](https://docs.astral.sh/uv/), then run `_install.bat`
to create the project environment and install dependencies.

# Installation
`_install.bat`

# Running
`_runner.vbs`

For development, run the app with `uv run --no-sync python main.py`. Check lint and
formatting with:

```powershell
uv run ruff check .
uv run ruff format --check .
```

The tray app uses `main.py` and callback-based webcam and microphone monitors.
The monitors publish complete application lists when activity changes, and the tray
app updates the LED only for those changes. The microphone monitor uses Core Audio
session and endpoint notifications; it does not capture audio.

The LED controller reuses its bulb connection but replaces it before a command if
the bulb instance is at least 25 minutes old. Set `max_bulb_age_seconds=0` when
constructing `LedController` to use a fresh bulb for every command, or `None` to
disable age-based replacement. After each command it polls over the existing
connection when available and logs the raw state response; an empty poll triggers
one retry with a new bulb. The latest poll response is available as
`LED_CONTROLLER.last_polled_state`.
