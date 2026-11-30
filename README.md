# LEDDoor
Meeting room status using LEDs

# Installation
`_install.bat`

# Running
`_runner.vbs`

The tray app polls the native webcam and microphone monitors in `webcam_monitor.status2`.
To use the registry backend, import `open_status_monitor` from `webcam_monitor.status`
instead. Both provide `with open_status_monitor() as check_status:`; each call to
`check_status()` returns `(camera_apps, microphone_apps)`. Pass `cleanup_entries=False`
to keep the original names and include ignored applications.
