from datetime import date
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, Date, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

if TYPE_CHECKING:
    from .grade import Grade


class Student(Base):
    __tablename__ = "students"

    __table_args__ = (
        UniqueConstraint("email", name="uq_student_email"),
        CheckConstraint("length(trim(first_name)) > 0", name="ck_student_first_name"),
        CheckConstraint("length(trim(last_name)) > 0", name="ck_student_last_name"),
        CheckConstraint(
            "enrollment_year >= 1900 AND enrollment_year <= 2100",
            name="ck_student_enrollment_year",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    enrollment_year: Mapped[int] = mapped_column(nullable=False)
    major: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)

    # Relationships
    grades: Mapped[List["Grade"]] = relationship(
        "Grade", back_populates="student", cascade="all, delete-orphan"
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def __repr__(self) -> str:
        return f"<Student(id={self.id}, name='{self.full_name}', email='{self.email}')>"
