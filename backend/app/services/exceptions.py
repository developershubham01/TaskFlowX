"""Centralized domain exceptions mapped to safe HTTP responses."""


class DomainError(Exception):
    """Base class for application domain errors."""


class AuthenticationError(DomainError):
    """Raised on invalid credentials, expired/tampered JWT, or revoked refresh tokens."""


class AuthorizationError(DomainError):
    """Raised when a user lacks permission for a workspace or resource."""


class NotFoundError(DomainError):
    """Raised when a requested resource does not exist or is not accessible."""


class ConflictError(DomainError):
    """Raised on uniqueness conflicts, optimistic lock mismatches, or state conflicts."""


class ValidationDomainError(DomainError):
    """Raised on domain-level validation errors."""
