"""The cost-pilot feature routes: inventory, scans and recommendations.

Single-user internal tool: the gateway signs the viewer in, and every route here serves the signed-in
user's own data, so the group declares an empty access rule the way the probe routes do.
"""

from fastapi import params

# This package names no URL segment of its own: `subscriptions.py` is `/api/subscriptions`.
segment = ""

# Empty is the declaration: every route here is served to the caller the gateway authenticated.
dependencies: tuple[params.Depends, ...] = ()
