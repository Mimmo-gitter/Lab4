from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, Integer, ForeignKey, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

if TYPE_CHECKING:
    from .teacher import Teacher
    from .lesson import Lesson
    from .grade import Grade


class Course(Base):
    __tablename__ = "courses"

    __table_args__ = (
        UniqueConstraint("code", name="uq_course_code"),
        CheckConstraint("length(trim(name)) > 0", name="ck_course_name"),
        CheckConstraint("credits >= 1 AND credits <= 10", name="ck_course_credits"),
        CheckConstraint(
            "max_students IS NULL OR max_students >= 1",
            name="ck_course_max_students",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    credits: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_students: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    teacher_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True
    )

    # Relationships
    teacher: Mapped[Optional["Teacher"]] = relationship("Teacher", back_populates="courses")
    lessons: Mapped[List["Lesson"]] = relationship(
        "Lesson", back_populates="course", cascade="all, delete-orphan"
    )
    grades: Mapped[List["Grade"]] = relationship(
        "Grade", back_populates="course", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Course(id={self.id}, code='{self.code}', name='{self.name}')>"
