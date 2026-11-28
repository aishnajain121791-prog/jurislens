"""Abstracted email delivery service with development console output."""

import sys
from typing import Protocol


class EmailSender(Protocol):
    """Protocol for transactional authentication emails."""

    def send_verification_email(self, recipient_email: str, verify_url: str) -> None:
        """Deliver an email address verification link."""

    def send_password_reset_email(self, recipient_email: str, reset_url: str) -> None:
        """Deliver a single-use password reset link."""


class DevConsoleEmailSender:
    """Development email sender that prints action links to the console."""

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled

    def send_verification_email(self, recipient_email: str, verify_url: str) -> None:
        """Print verification link to stderr in development mode."""
        if self._enabled:
            print(
                f"[DEV EMAIL] To: {recipient_email} | Verify Email: {verify_url}",
                file=sys.stderr,
                flush=True,
            )

    def send_password_reset_email(self, recipient_email: str, reset_url: str) -> None:
        """Print password reset link to stderr in development mode."""
        if self._enabled:
            print(
                f"[DEV EMAIL] To: {recipient_email} | Reset Password: {reset_url}",
                file=sys.stderr,
                flush=True,
            )
