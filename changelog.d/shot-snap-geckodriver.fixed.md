- **`cramera-shot` finishes with the snap geckodriver.** Started from an application
  confined by an AppArmor profile of its own, such as the Claude desktop app,
  `cramera-shot --browser firefox` could not stop Ubuntu's snap geckodriver: the
  snap's profile refuses that application's signals, so stopping the driver raised a
  `PermissionError`, and the command exited 1 without writing its `--report`. A driver
  that refuses to be stopped is now left running, its port remembered in
  `~/.cache/cramera/geckodriver-ports`, and later runs take a free driver from there
  instead of starting another, forgetting those that are gone. The report is written
  as soon as the screenshot is taken. `--driver-port PORT` uses the driver listening
  on that port, after checking through its `/status` that it is a free driver of the
  asked browser: a geckodriver asked for Chrome, or a port without a WebDriver, now
  ends in a one-line error instead of an HTTP 500 traceback. A driver that ignores the
  request to stop is killed (#125).
