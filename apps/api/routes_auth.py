"""
User profiles (admin, institution, student, verifier): sign-up, sign-in, the signed-in profile,
the admin's list of accounts, and the demo accounts created at startup.
"""
from datetime import datetime, timezone
from typing import Annotated, Literal, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator
from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from auth import generate_token, hash_password, verify_password
from deps import current_user, get_db, require_roles

router = APIRouter()

# Quick sign-in buttons on the login page; created at startup when missing. The student owns the
# seeded certificate ARTP-DEG-2024-CS001 (demo_data.py), so the vault is not empty.
DEMO_ACCOUNTS = [
    {"email": "admin@artportal.network", "password": "Admin@123", "role": "admin", "name": "Admin User"},
    {"email": "registrar@nit.edu", "password": "Registrar@123", "role": "institution",
     "name": "Institution Administrator", "institution_name": "National Institute of Technology"},
    {"email": "student@institution.edu", "password": "Student@123", "role": "student", "name": "Student User",
     "institution_name": "National Institute of Technology", "student_id": "ARTP21CS042"},
    {"email": "verifier@artportal.demo", "password": "Verifier@123", "role": "verifier", "name": "Verifier User"},
]
PROFILE_FIELDS = ("name", "role", "institution_name", "student_id")

Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True)]
NewEmail = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


def normalize_role(role):
    """The Flask version stored institution profiles as "university"."""
    return "institution" if role == "university" else role


class Profile(BaseModel):
    id: str
    name: str
    email: str
    role: str = Field(description="admin, institution, student or verifier")
    institution_name: Optional[str] = None
    institution: Optional[str] = Field(None, description="Same as institution_name (the key older web pages read)")
    student_id: Optional[str] = None
    wallet: Optional[str] = None
    created_at: Optional[datetime] = None


class SignedIn(BaseModel):
    token: str = Field(description="Send it as 'Authorization: Bearer <token>'; valid for 24 hours")
    user: Profile


class UserList(BaseModel):
    users: list[Profile]


class RegisterRequest(BaseModel):
    name: Name
    email: NewEmail
    password: str = Field(min_length=8, max_length=128)
    role: Literal["institution", "student", "verifier"] = Field("student", description="Admin accounts cannot be self-registered")
    institution_name: Optional[Text] = Field(None, description="Required for an institution account")
    student_id: Optional[Text] = Field(None, description="The student ID printed on the student's issued certificates")

    @field_validator("role", mode="before")
    @classmethod
    def accept_university(cls, role):
        return normalize_role(role)

    @model_validator(mode="after")
    def institution_is_named(self):
        if self.role == "institution" and not self.institution_name:
            raise ValueError("institution_name is required for an institution account")
        return self


class LoginRequest(BaseModel):
    email: Email
    password: str


class ProfileUpdate(BaseModel):
    """Fields left out (or null) stay as they are; an empty institution name or wallet clears it."""
    name: Optional[Name] = None
    institution_name: Optional[Text] = None
    wallet: Optional[str] = Field(None, pattern=r"^(0x[0-9a-fA-F]{40})?$", description="Ethereum address")


def profile(doc: dict) -> Profile:
    """A users document as the API returns it (never the password hash)."""
    return Profile(
        id=str(doc["_id"]),
        name=doc["name"],
        email=doc["email"],
        role=normalize_role(doc["role"]),
        institution_name=doc.get("institution_name"),
        institution=doc.get("institution_name"),
        student_id=doc.get("student_id"),
        wallet=doc.get("wallet"),
        created_at=doc.get("createdAt"),
    )


def signed_in(user: Profile) -> dict:
    claims = {
        "user_id": user.id,
        "role": user.role,
        "email": user.email,
        "name": user.name,
        "institution_name": user.institution_name,
        "student_id": user.student_id,
    }
    return {"token": generate_token(claims), "user": user}


def new_user(fields: dict) -> dict:
    """users document for a new account, from its sign-up fields (email, password, name, role, ...)."""
    return {
        **{field: fields.get(field) for field in PROFILE_FIELDS},
        "email": fields["email"],
        "passwordHash": hash_password(fields["password"]),
        "wallet": None,
        "createdAt": datetime.now(timezone.utc),
    }


def prepare_users(db: Database):
    """
    Startup: one account per email, profiles stored by the Flask version converted (role "university",
    institution object), and the demo accounts present.
    """
    db.users.create_index("email", unique=True)

    db.users.update_many({"role": "university"}, {"$set": {"role": "institution"}})
    for doc in db.users.find({"institution": {"$exists": True}}):
        institution = doc["institution"]
        name = institution.get("name") if isinstance(institution, dict) else institution
        db.users.update_one(
            {"_id": doc["_id"]},
            {"$set": {"institution_name": doc.get("institution_name") or name}, "$unset": {"institution": ""}},
        )

    for account in DEMO_ACCOUNTS:
        existing = db.users.find_one({"email": account["email"]})
        if existing is None:
            db.users.insert_one(new_user(account))
            continue
        # Demo accounts created by older versions lack newer profile fields (e.g. the student ID)
        missing = {field: account[field] for field in PROFILE_FIELDS if account.get(field) and not existing.get(field)}
        if missing:
            db.users.update_one({"_id": existing["_id"]}, {"$set": missing})


@router.post("/register", status_code=201, response_model=SignedIn)
def register(body: RegisterRequest, db: Database = Depends(get_db)):
    """Creates an institution, student or verifier account and signs it in."""
    doc = new_user(body.model_dump())
    try:
        db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Email already registered")
    return signed_in(profile(doc))


@router.post("/login", response_model=SignedIn)
def login(body: LoginRequest, db: Database = Depends(get_db)):
    doc = db.users.find_one({"email": body.email})
    if doc is None or not verify_password(doc["passwordHash"], body.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return signed_in(profile(doc))


@router.get("/me", response_model=Profile)
def me(user: dict = Depends(current_user), db: Database = Depends(get_db)):
    """The signed-in profile, read from the database (the token's copy may be older)."""
    doc = db.users.find_one({"_id": ObjectId(user["user_id"])})
    if doc is None:
        raise HTTPException(status_code=404, detail="User not found")
    return profile(doc)


@router.patch("/me", response_model=SignedIn)
def update_me(body: ProfileUpdate, user: dict = Depends(current_user), db: Database = Depends(get_db)):
    """Edits the signed-in profile and returns a new token, since the token carries the name and institution."""
    changes = {field: value or None for field, value in body.model_dump(exclude_none=True).items()}
    doc = db.users.find_one_and_update(
        {"_id": ObjectId(user["user_id"])},
        {"$set": {**changes, "updatedAt": datetime.now(timezone.utc)}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="User not found")
    return signed_in(profile(doc))


@router.get("/users", response_model=UserList, dependencies=[Depends(require_roles("admin"))])
def list_users(db: Database = Depends(get_db)):
    """Every account, oldest first (admin only)."""
    return {"users": [profile(doc) for doc in db.users.find().sort("_id")]}


@router.get("/demo-accounts")
def demo_accounts():
    """Sign-in details of the demo accounts, for the login page's quick buttons."""
    return {"accounts": [{key: account[key] for key in ("email", "password", "role", "name")} for account in DEMO_ACCOUNTS]}
