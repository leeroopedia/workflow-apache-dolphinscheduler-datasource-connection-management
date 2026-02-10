"""
Password encoding and decoding utilities.

Provides obfuscation for stored database passwords using Base64 encoding
with a configurable salt. When encryption is enabled, passwords are stored
as Base64(salt + Base64(password)) rather than in plaintext.

Mirrors: PasswordUtils.java

Note: This provides obfuscation, not cryptographic security. For production
use, consider integrating with a secrets manager (HashiCorp Vault, AWS
Secrets Manager, etc.).
"""

from __future__ import annotations

import base64
import logging
import os

logger = logging.getLogger(__name__)

# Configuration via environment variables
_ENCRYPTION_ENABLED = os.environ.get("DATASOURCE_ENCRYPTION_ENABLE", "false").lower() == "true"
_ENCRYPTION_SALT = os.environ.get("DATASOURCE_ENCRYPTION_SALT", "!@#$%^&*")


class PasswordUtils:
    """Handles password encoding and decoding for datasource credentials.

    When encryption is enabled (DATASOURCE_ENCRYPTION_ENABLE=true),
    passwords are obfuscated using a two-layer Base64 encoding with a
    configurable salt prefix. This matches DolphinScheduler's behavior.

    When encryption is disabled, passwords pass through unchanged.
    """

    @staticmethod
    def encode_password(password: str) -> str:
        """Encode a plaintext password for storage.

        If encryption is enabled:
            result = Base64(salt + Base64(password))
        If encryption is disabled:
            result = password (unchanged)

        Args:
            password: Plaintext password to encode.

        Returns:
            Encoded password string.
        """
        if not password:
            return password

        if not _ENCRYPTION_ENABLED:
            return password

        # Layer 1: Base64 encode the password
        inner = base64.b64encode(password.encode("utf-8")).decode("utf-8")
        # Layer 2: Prepend salt and Base64 encode the result
        salted = _ENCRYPTION_SALT + inner
        outer = base64.b64encode(salted.encode("utf-8")).decode("utf-8")

        return outer

    @staticmethod
    def decode_password(encoded_password: str) -> str:
        """Decode an encoded password back to plaintext.

        If encryption is enabled, reverses the two-layer Base64 encoding.
        If encryption is disabled, returns the password unchanged.

        Args:
            encoded_password: Previously encoded password string.

        Returns:
            Decoded plaintext password.
        """
        if not encoded_password:
            return encoded_password

        if not _ENCRYPTION_ENABLED:
            return encoded_password

        try:
            # Layer 1: Base64 decode to get salt + inner
            salted = base64.b64decode(encoded_password.encode("utf-8")).decode("utf-8")

            # Validate salt prefix
            if not salted.startswith(_ENCRYPTION_SALT):
                logger.warning(
                    "Password salt mismatch during decoding. "
                    "The encryption salt may have changed."
                )
                return encoded_password

            # Remove salt prefix
            inner = salted[len(_ENCRYPTION_SALT):]

            # Layer 2: Base64 decode the inner value
            password = base64.b64decode(inner.encode("utf-8")).decode("utf-8")
            return password

        except Exception:
            logger.warning("Failed to decode password, returning as-is", exc_info=True)
            return encoded_password

    @staticmethod
    def is_encryption_enabled() -> bool:
        """Check whether password encryption is enabled.

        Returns:
            True if DATASOURCE_ENCRYPTION_ENABLE is set to "true".
        """
        return _ENCRYPTION_ENABLED
