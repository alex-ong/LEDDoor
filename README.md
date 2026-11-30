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

The tray app polls the native webcam and microphone monitors in `webcam_monitor.status2`.
To use the registry backend, import `open_status_monitor` from `webcam_monitor.status`
instead. Both provide `with open_status_monitor() as check_status:`; each call to
`check_status()` returns `(camera_apps, microphone_apps)`. Pass `cleanup_entries=False`
to keep the original names and include ignored applications.
