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
