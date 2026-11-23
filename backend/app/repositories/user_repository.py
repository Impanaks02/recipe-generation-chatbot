from typing import Optional

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User, UserPreference


class UserRepository:
    @staticmethod
    def create(db: Session, user: User) -> User:
        db.add(user)
        db.flush()
        return user

    @staticmethod
    def get_by_email(db: Session, email: str) -> Optional[User]:
        return db.scalar(select(User).where(User.email == email))

    @staticmethod
    def get_by_id(db: Session, user_id: uuid.UUID) -> Optional[User]:
        return db.get(User, user_id)

    @staticmethod
    def get_preferences(db: Session, user_id: uuid.UUID) -> Optional[UserPreference]:
        return db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
