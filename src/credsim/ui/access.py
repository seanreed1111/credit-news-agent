"""Who may use the paid LLM analyst from the dashboard, and how much. Pure logic, no Streamlit.

The dashboard can be served to strangers (docs/deployment-plan.md). The paid analyst is then gated:

- ``credsim ui`` on a loopback address is the owner's own machine, so it is trusted and ungated; it
  tells the dashboard so with ``TRUSTED_LOCAL_ARG`` after Streamlit's ``--``. Anything else (Streamlit
  Community Cloud runs the script itself, a container listens on 0.0.0.0) is gated.
- A gated session offers the paid analyst only after the visitor enters the access code
  (``Settings.demo_access_code``). No code configured means the gate never opens, even with a key set.
- An unlocked session may send at most ``Settings.demo_real_item_limit`` news items to the model.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

from pydantic import SecretStr

TRUSTED_LOCAL_ARG = "--trusted-local"
LOOPBACK_ADDRESSES = frozenset({"localhost", "127.0.0.1", "::1"})
MIN_CODE_LENGTH = 12
MAX_CODE_ATTEMPTS = 5


def is_loopback(address: str) -> bool:
    """True when the server listens only on this computer."""
    return address.strip().lower() in LOOPBACK_ADDRESSES


def is_trusted_local(script_args: list[str]) -> bool:
    """True when ``credsim ui`` started the dashboard on a loopback address (see ``launch.py``)."""
    return TRUSTED_LOCAL_ARG in script_args


def usable_code(code: SecretStr | None) -> SecretStr | None:
    """The configured access code, or None when there is none or it is too short to resist guessing."""
    if code is None or len(code.get_secret_value().strip()) < MIN_CODE_LENGTH:
        return None
    return code


def code_matches(entered: str, expected: SecretStr | None) -> bool:
    """Constant-time check of a visitor's code. Hashing first makes the comparison length-independent."""
    if expected is None or not entered.strip():
        return False
    given = hashlib.sha256(entered.strip().encode("utf-8")).digest()
    wanted = hashlib.sha256(
        expected.get_secret_value().strip().encode("utf-8")
    ).digest()
    return hmac.compare_digest(given, wanted)


@dataclass(frozen=True, slots=True)
class Budget:
    """How many news items an unlocked session may still send to the paid model."""

    limit: int
    used: int = 0

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)

    def allows(self, items: int) -> bool:
        return 0 < items <= self.remaining

    def spend(self, items: int) -> Budget:
        return Budget(self.limit, self.used + max(items, 0))
