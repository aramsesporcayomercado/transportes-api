from __future__ import annotations
import sys
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken

User = get_user_model()


@database_sync_to_async
def _get_user_from_token(token_str: str):
    
    try:
        
        token   = AccessToken(token_str)
        user_id = token["user_id"]
        
        user    = User.objects.get(pk=user_id)
        
        return user
    except (InvalidToken, TokenError) as e:
        print(f"token inválido: {e}", flush=True)
        return AnonymousUser()
    except User.DoesNotExist:
        print(f" usuario no existe: {user_id}", flush=True)
        return AnonymousUser()
    except Exception as exc:
        print(f" error: {type(exc).__name__}: {exc}", flush=True)
        return AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            query_string = scope.get("query_string", b"").decode()
            params       = parse_qs(query_string)
            token_list   = params.get("token", [])


            if token_list:
                
                scope["user"] = await _get_user_from_token(token_list[0])
                
            else:
                scope["user"] = AnonymousUser()

        return await super().__call__(scope, receive, send)