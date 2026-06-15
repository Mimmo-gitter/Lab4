from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

if TYPE_CHECKING:
    from .course import Course


class Teacher(Base):
    __tablename__ = "teachers"

    __table_args__ = (
        UniqueConstraint("email", name="uq_teacher_email"),
        CheckConstraint("length(trim(first_name)) > 0", name="ck_teacher_first_name"),
        CheckConstraint("length(trim(last_name)) > 0", name="ck_teacher_last_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    department: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Relationships
    courses: Mapped[List["Course"]] = relationship("Course", back_populates="teacher")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def __repr__(self) -> str:
        return f"<Teacher(id={self.id}, name='{self.full_name}', dept='{self.department}')>"
