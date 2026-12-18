"""Bounded clients and helpers shared by the on-demand network lookup tools.

Nothing in this package touches a database, runs a shell command or sends traffic at import time.
Blocking network calls are exposed as synchronous functions plus `a*` wrappers that run them in a
thread, so callers on the API event loop never block it.
"""
