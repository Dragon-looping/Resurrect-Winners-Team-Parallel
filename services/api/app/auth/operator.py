"""Shared-key access control for operator (web workspace) endpoints.

The gate is active only when OPERATOR_ACCESS_KEY is set. Production refuses to start
without it; local development and tests stay open when it is unset.
"""

import hmac

from fastapi import Depends, Header, HTTPException, status

from app.core.config import get_settings

OPERATOR_KEY_HEADER = "X-Operator-Key"


def has_operator_access(
    x_operator_key: str | None = Header(default=None, alias=OPERATOR_KEY_HEADER),
) -> bool:
    """Return True for a valid operator key; reject an invalid one."""
    expected = get_settings().operator_access_key.strip()
    if not expected or not x_operator_key:
        return False
    if not hmac.compare_digest(x_operator_key.strip().encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid operator access key.",
        )
    return True


def require_operator(is_operator: bool = Depends(has_operator_access)) -> None:
    """Require the operator key whenever one is configured."""
    if is_operator or not get_settings().operator_access_key.strip():
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Operator access key required.",
    )
