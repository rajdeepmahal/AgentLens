"""
JWT Token class for encapsulating token logic

Replaces primitive string obsession with a proper domain object.
Encapsulates parsing, expiry checking, and header formatting.
"""
import base64
import json
import time
import logging
from dataclasses import dataclass
from typing import Optional
from config.constants import JWTSettings

logger = logging.getLogger(__name__)


@dataclass
class JWTToken:
    """
    JWT Token with expiry tracking and validation.
    
    Encapsulates JWT token logic that was previously scattered
    across the codebase as static methods and string manipulation.
    
    Attributes:
        raw_token: The raw JWT token string
        expires_at: Unix timestamp when token expires (None if missing)
        parsed_payload: Decoded JWT payload (None if parsing failed)
    """
    raw_token: str
    expires_at: Optional[float] = None
    parsed_payload: Optional[dict] = None
    
    @classmethod
    def parse(cls, token_str: str) -> "JWTToken":
        """
        Parse a JWT token string and extract expiry information.
        
        Args:
            token_str: Raw JWT token string
        
        Returns:
            JWTToken instance with parsed expiry info
        
        Raises:
            ValueError: If token format is invalid
        
        Example:
            >>> token = JWTToken.parse("eyJ...")
            >>> if token.is_expired():
            ...     print("Token expired!")
        """
        if not token_str or not isinstance(token_str, str):
            raise ValueError("Token must be a non-empty string")
        
        if "." not in token_str:
            raise ValueError("Invalid JWT format: missing separators")
        
        try:
            parts = token_str.split(".")
            if len(parts) < JWTSettings.MIN_JWT_PARTS:
                raise ValueError(f"Invalid JWT: expected at least {JWTSettings.MIN_JWT_PARTS} parts, got {len(parts)}")
            
            # Decode payload (second part)
            payload_b64 = parts[1]
            
            # Add padding if needed (JWT base64 may omit padding)
            missing_padding = len(payload_b64) % 4
            if missing_padding:
                payload_b64 += "=" * (4 - missing_padding)
            
            # Decode and parse payload
            payload_bytes = base64.b64decode(payload_b64)
            payload = json.loads(payload_bytes.decode("utf-8"))
            
            # Extract expiry timestamp
            exp = payload.get("exp")
            
            if exp is None:
                logger.warning("JWT missing 'exp' field - token will be treated as expired")
            
            return cls(
                raw_token=token_str,
                expires_at=exp,
                parsed_payload=payload
            )
        
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as e:
            logger.warning(f"Failed to parse JWT token: {e}")
            # Return token with no expiry info (will be treated as expired)
            return cls(raw_token=token_str, expires_at=None, parsed_payload=None)
    
    def is_expired(self, buffer_seconds: int = JWTSettings.EXPIRY_BUFFER_SECONDS) -> bool:
        """
        Check if token is expired or will expire within buffer_seconds.
        
        Args:
            buffer_seconds: Buffer time in seconds before actual expiry
                          (default: 5 minutes from JWTSettings)
        
        Returns:
            True if token is expired or will expire soon, False otherwise
        
        Example:
            >>> token = JWTToken.parse("eyJ...")
            >>> # Check if token expires in next 5 minutes
            >>> if token.is_expired():
            ...     refresh_token()
        """
        if self.expires_at is None:
            return True  # Fail-safe: treat tokens without expiry as expired
        
        current_time = time.time()
        return (current_time + buffer_seconds) >= self.expires_at
    
    def time_until_expiry(self) -> Optional[float]:
        """
        Get time remaining until token expiry.
        
        Returns:
            Seconds until expiry, or None if no expiry info
        
        Example:
            >>> token = JWTToken.parse("eyJ...")
            >>> seconds_left = token.time_until_expiry()
            >>> if seconds_left and seconds_left < 300:
            ...     print("Token expires in less than 5 minutes!")
        """
        if self.expires_at is None:
            return None
        
        return self.expires_at - time.time()
    
    def as_bearer_header(self) -> str:
        """
        Format token as Authorization header value.
        
        Returns:
            Token with "Bearer " prefix if not already present
        
        Example:
            >>> token = JWTToken.parse("eyJ...")
            >>> headers = {"Authorization": token.as_bearer_header()}
        """
        if self.raw_token.startswith("Bearer "):
            return self.raw_token
        return f"Bearer {self.raw_token}"
    
    def get_claim(self, claim_name: str, default=None):
        """
        Get a claim value from the JWT payload.
        
        Args:
            claim_name: Name of the claim (e.g., "sub", "iss", "aud")
            default: Default value if claim not found
        
        Returns:
            Claim value or default
        
        Example:
            >>> token = JWTToken.parse("eyJ...")
            >>> user_id = token.get_claim("sub")
            >>> roles = token.get_claim("roles", [])
        """
        if self.parsed_payload is None:
            return default
        return self.parsed_payload.get(claim_name, default)
    
    def __str__(self) -> str:
        """Return raw token string"""
        return self.raw_token
    
    def __repr__(self) -> str:
        """Return detailed representation for debugging"""
        if self.expires_at:
            time_left = self.time_until_expiry()
            if time_left and time_left > 0:
                status = f"expires in {int(time_left)}s"
            else:
                status = "expired"
        else:
            status = "no expiry"
        
        return f"JWTToken(status={status}, token={self.raw_token[:20]}...)"
    
    def __bool__(self) -> bool:
        """Token is truthy if it has a raw_token and is not expired"""
        return bool(self.raw_token) and not self.is_expired()

