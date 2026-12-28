
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from pwdlib import PasswordHash
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Database location
BASE_DIR = Path(__file__).resolve().parents[3]
DB_PATH = BASE_DIR / "data" / "users.db"

# Password hashing
password_hash = PasswordHash.recommended()

# JWT settings
SECRET_KEY = "CHANGE_THIS_TO_A_LONG_RANDOM_SECRET_KEY"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60


# Create database and users table
def create_database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                hashed_password TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


create_database()


# Request models
class SignupRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


# Create JWT token
def create_access_token(email: str):
    expires = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": email,
        "exp": expires
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


# Signup endpoint
@router.post("/signup")
def signup(user: SignupRequest):
    if len(user.password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 8 characters"
        )

    hashed_password = password_hash.hash(user.password)

    try:
        with sqlite3.connect(DB_PATH) as connection:
            connection.execute(
                """
                INSERT INTO users (email, hashed_password, created_at)
                VALUES (?, ?, ?)
                """,
                (
                    user.email.lower(),
                    hashed_password,
                    datetime.now(timezone.utc).isoformat()
                )
            )

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=400,
            detail="Email is already registered"
        )

    return {"message": "Account created successfully"}


# Login endpoint
@router.post("/login")
def login(user: LoginRequest):
    with sqlite3.connect(DB_PATH) as connection:
        result = connection.execute(
            "SELECT hashed_password FROM users WHERE email = ?",
            (user.email.lower(),)
        ).fetchone()

    if not result or not password_hash.verify(user.password, result[0]):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password"
        )

    token = create_access_token(user.email.lower())

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer"
    }
