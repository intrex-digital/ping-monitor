"""The application version, in one place.

It lives outside `app.main` so a command such as `PulseMonitor.exe --version` does not have to build
the application (which reads the protected configuration) before it can print a version.
"""

APP_VERSION = "2.0.28"

__all__ = ["APP_VERSION"]
