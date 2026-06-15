from datetime import date
from typing import Optional, TYPE_CHECKING
from sqlalchemy import String, Date, Float, ForeignKey, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

if TYPE_CHECKING:
    from .student import Student
    from .course import Course


class Grade(Base):
    __tablename__ = "grades"

    __table_args__ = (
        UniqueConstraint(
            "student_id", "course_id", "grade_type",
            name="uq_grade_student_course_type",
        ),
        CheckConstraint("value >= 0.0 AND value <= 100.0", name="ck_grade_value"),
        CheckConstraint("length(trim(grade_type)) > 0", name="ck_grade_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    value: Mapped[float] = mapped_column(Float, nullable=False)
    grade_type: Mapped[str] = mapped_column(String(50), nullable=False, default="final")
    graded_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Relationships
    student: Mapped["Student"] = relationship("Student", back_populates="grades")
    course: Mapped["Course"] = relationship("Course", back_populates="grades")

    @property
    def letter_grade(self) -> str:
        if self.value >= 90:
            return "A"
        elif self.value >= 80:
            return "B"
        elif self.value >= 70:
            return "C"
        elif self.value >= 60:
            return "D"
        return "F"

    def __repr__(self) -> str:
        return (
            f"<Grade(id={self.id}, student_id={self.student_id}, "
            f"course_id={self.course_id}, value={self.value})>"
        )
