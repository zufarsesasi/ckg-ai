from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class SimpusSsoRequest(BaseModel):
    # SIMPUS launch token (compact RS256 JWS, see app/core/simpus_sso.py).
    token: str = Field(min_length=1, max_length=8192)
