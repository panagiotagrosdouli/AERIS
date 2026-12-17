"""Optional shared-token gate for the local API; not production IAM."""
import os,secrets
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

class TokenGate(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        token=os.environ.get("AERIS_API_TOKEN")
        if token and request.url.path!="/health":
            given=request.headers.get("authorization","")
            if not secrets.compare_digest(given.encode(),("Bearer "+token).encode()):
                return JSONResponse({"detail":"Authentication required"},status_code=401,headers={"WWW-Authenticate":"Bearer","Cache-Control":"no-store"})
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        if token:response.headers["Cache-Control"]="no-store"
        return response
