"""Enforce the upload budget for length-prefixed and chunked HTTP requests."""
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from documents import MAX_BYTES

REQUEST_BYTES = MAX_BYTES + 131_072


class RequestLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size = Headers(scope=scope).get("content-length")
        rejected = JSONResponse({"detail": "요청 크기 제한을 넘었습니다."}, status_code=413)
        if size and (not size.isascii() or not size.isdecimal() or len(size) > 12 or int(size) > REQUEST_BYTES):
            return await rejected(scope, receive, send)
        if not size and scope["method"] in ("POST", "PUT", "PATCH"):
            # ASGI servers validate declared Content-Length. Bound streamed bodies before multipart parsing.
            content = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return None
                part = message.get("body", b"")
                if len(content) + len(part) > REQUEST_BYTES:
                    return await rejected(scope, receive, send)
                content.extend(part)
                if not message.get("more_body"):
                    break
            payload = bytes(content)
            sent = False
            async def replay():
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": payload, "more_body": False}
            return await self.app(scope, replay, send)
        return await self.app(scope, receive, send)

