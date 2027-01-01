from __future__ import annotations
import logging
import time
from fastapi import HTTPException , Request , Response , status

from app.core.cache import get_redis_client
from app.core.metrics import RATE_LIMIT_BLOCKED_TOTAL
from app.core.security import decode_token

logger = logging.getLogger("twiggy.rate_limit")

_INCR_WITH_TTL_LUA = """
local current = redis.call('INCR' , KEYS[1])
if current == 1 then 
    redis.call('EXPIRE' , KEYS[1] , ARGV[1])
end
local ttl = redis.call('TTL' , KEYS[1])
return {current , ttl}
"""

def _client_identifier(request : Request):
    auth_header = request.headers.get("Authorization" , "")
    if auth_header.startswith("Bearer " ):
        token = auth_header.removeprefix("Bearer ").strip()
        if token :
            try :
                user_id = decode_token(token)
                return f"u:{user_id}"
            
            except Exception :
                pass
    #from a proxy
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        # Behind Nginx/Vercel, the first IP in X-Forwarded-For is the real client
        client_ip = forwarded_for.split(",")[0].strip()
        if client_ip:
            return f"ip:{client_ip}"

    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"

def check_rate_limit(
    * , 
    bucket : str , 
    identifier : str , 
    max_req : int , 
    window_sec : int
) -> tuple [bool , int , int]:
    client = get_redis_client()
    if client is None:
        return True , max_req , 0
    
    window_id = int(time.time()) // window_sec
    key = f"rate:{bucket}:{identifier}:{window_id}"

    try:
        current , ttl = client.eval(_INCR_WITH_TTL_LUA , 1, key , window_sec)
        current = int(current)
        ttl = max(1 , int(ttl))
    except Exception:
        logger.warning("Rate limit check failed for key=%s (fail-open).", key, exc_info=True)
        return True , max_req , 0

    remaining = max(0 , max_req - current)
    allowed = current <= max_req
    retry_after = 0 if allowed else ttl
    return allowed , remaining , retry_after


def rate_limiter(
    * , 
    bucket : str , 
    max_req  : int , 
    window_sec : int = 60     
    
):
    def _dependency(request : Request , response : Response):
        identifier = _client_identifier(request)
        allowed , remaining , retry_after = check_rate_limit(bucket= bucket , identifier=identifier , max_req= max_req , window_sec=window_sec)
        rl_headers = {
            "X-RateLimit-Limit": str(max_req),
            "X-RateLimit-Remaining": str(remaining),
        }
        request.state.rate_limit_headers = rl_headers
        for k, v in rl_headers.items():
            response.headers[k] = v

        if not allowed :
            RATE_LIMIT_BLOCKED_TOTAL.labels(bucket).inc()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Try again in {retry_after} seconds.",
                headers={**rl_headers, "Retry-After": str(retry_after)},
            )

    return _dependency


    