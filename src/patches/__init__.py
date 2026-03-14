# Patches for third-party libraries.
# Import this module early to apply all patches.

from src.patches.scenario_reverse_roles import apply as _apply_reverse_roles

_apply_reverse_roles()
