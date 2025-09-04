"""
Security Service for NeuraMatrix Local AI Kit
Handles input validation, sanitization, and security checks
"""
import re
import hashlib
import secrets
import logging
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
import bleach
from werkzeug.utils import secure_filename
import validators
from flask import request, current_app
import time
import json

logger = logging.getLogger(__name__)


class SecurityError(Exception):
    """Custom exception for security-related errors"""
    pass


class RateLimitExceeded(SecurityError):
    """Raised when rate limit is exceeded"""
    pass


class SecurityService:
    """Service class for security operations"""
    
    # Rate limiting storage (in production, use Redis or database)
    _rate_limit_storage = {}
    
    # Allowed HTML tags for sanitization
    ALLOWED_TAGS = ['b', 'i', 'u', 'em', 'strong', 'p', 'br', 'ul', 'ol', 'li']
    ALLOWED_ATTRIBUTES = {}
    
    # Dangerous file patterns
    DANGEROUS_EXTENSIONS = {
        'exe', 'bat', 'cmd', 'com', 'pif', 'scr', 'vbs', 'js', 'jar', 'py', 'php',
        'pl', 'sh', 'ps1', 'msi', 'app', 'deb', 'rpm', 'dmg', 'iso', 'bin'
    }
    
    # SQL injection patterns
    SQL_INJECTION_PATTERNS = [
        r"(\b(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|EXEC|EXECUTE)\b)",
        r"(\b(UNION|OR|AND)\s+\d+\s*=\s*\d+)",
        r"(--|;|\/\*|\*\/)",
        r"(\b(xp_|sp_)\w+)",
        r"(char\s*\(\d+\))",
    ]
    
    @staticmethod
    def sanitize_input(user_input: str, max_length: int = 5000) -> str:
        """Sanitize user input to prevent XSS and other attacks"""
        if not user_input or not isinstance(user_input, str):
            return ""
        
        # Limit input length
        if len(user_input) > max_length:
            logger.warning(f"Input truncated from {len(user_input)} to {max_length} characters")
            user_input = user_input[:max_length]
        
        # Remove null bytes and control characters
        user_input = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', user_input)
        
        # Sanitize HTML
        sanitized = bleach.clean(
            user_input,
            tags=SecurityService.ALLOWED_TAGS,
            attributes=SecurityService.ALLOWED_ATTRIBUTES,
            strip=True
        )
        
        return sanitized.strip()
    
    @staticmethod
    def validate_filename(filename: str) -> Tuple[bool, str]:
        """Validate uploaded filename for security"""
        if not filename:
            return False, "Filename cannot be empty"
        
        # Secure the filename
        secured_name = secure_filename(filename)
        if not secured_name: