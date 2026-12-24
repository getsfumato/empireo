"""Verify short-lived MCP service assertions only on allowlisted read operations."""

import time

import jwt
from fastapi import HTTPException, Request

from empireo_api.auth.clerk import Claims
from empireo_api.settings import settings

PREFIX = "empireo_mcp_"
BRAIN = "/api/b/{owner}/{project}/{brain}"
READ_ROUTES = {
    ("GET", "/api/projects/index"),
    ("GET", "/api/projects/{owner}/{slug}/brains"),
    ("GET", BRAIN + "/selection"),
    ("GET", BRAIN + "/history"),
    ("GET", BRAIN + "/modules/{memory_type}/blocks"),
    ("GET", BRAIN + "/blocks/{block_id}"),
    ("GET", BRAIN + "/content/{digest}"),
    ("POST", BRAIN + "/search"),
    ("POST", BRAIN + "/explain"),
}


def verify_read(request: Request, token: str) -> Claims:
    denied = HTTPException(401, "invalid read credential")
    path = settings.mcp_public_key_file
    if not path or (request.method, "/api" + request.scope["route"].path) not in READ_ROUTES:
        raise denied
    try:
        data = jwt.decode(
            token.removeprefix(PREFIX),
            path.read_bytes(),
            algorithms=["EdDSA"],
            audience="empireo-api-read",
            issuer="empireo-mcp",
            options={"require": ["exp", "iat", "sub", "target"], "strict_aud": True},
        )
        if not isinstance(data["sub"], str) or not data["sub"] or not isinstance(data["exp"], int):
            raise denied
        if data["exp"] > time.time() + 30 or data["target"] != f"{request.method} {request.url.path}":
            raise denied
        return Claims(sub=data["sub"], sid=None, azp=None, exp=data["exp"], raw=data)
    except (jwt.PyJWTError, OSError, TypeError, ValueError):
        raise denied from None
