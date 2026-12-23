"""GZip middleware that respects Accept-Encoding quality values."""

from starlette.datastructures import Headers
from starlette.middleware.gzip import GZipMiddleware


def accepts_gzip(value: str) -> bool:
    """Return True only when gzip is explicitly acceptable (q > 0)."""
    for part in value.split(","):
        coding, *params = [item.strip() for item in part.split(";")]
        if coding.lower() != "gzip":
            continue
        quality = 1.0
        for param in params:
            if param.lower().startswith("q="):
                try:
                    quality = float(param[2:])
                except ValueError:
                    quality = 0.0
        return quality > 0
    return False


class NegotiatingGZipMiddleware(GZipMiddleware):
    """Starlette's GZipMiddleware treats ``gzip;q=0`` as acceptable; fix that."""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            if not accepts_gzip(headers.get("accept-encoding", "")):
                scope = dict(scope)
                scope["headers"] = [
                    (name, value) for name, value in scope["headers"]
                    if name.lower() != b"accept-encoding"
                ]
                scope["headers"].append((b"accept-encoding", b"identity"))
        await super().__call__(scope, receive, send)
