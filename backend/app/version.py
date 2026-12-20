"""The application version, in one place.

It lives outside `app.main` so a command such as `PingMonitor.exe --version` does not have to build
the application (which reads the protected configuration) before it can print a version.
"""

APP_VERSION = "1.9.11"

__all__ = ["APP_VERSION"]
