"""Windows networking calls: ICMP, traceroute and DNS.

Only this package may call the Windows networking APIs. It sits behind an interface so tests can
substitute a fake implementation.
"""
