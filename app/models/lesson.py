from datetime import datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import String, DateTime, ForeignKey, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

if TYPE_CHECKING:
    from .course import Course


class Lesson(Base):
    __tablename__ = "lessons"

    __table_args__ = (
        CheckConstraint("length(trim(topic)) > 0", name="ck_lesson_topic"),
        CheckConstraint(
            "end_time IS NULL OR end_time > start_time", name="ck_lesson_time_order"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    topic: Mapped[str] = mapped_column(String(300), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    room: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    lesson_type: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, default="lecture"
    )

    # Relationships
    course: Mapped["Course"] = relationship("Course", back_populates="lessons")

    def __repr__(self) -> str:
        return f"<Lesson(id={self.id}, topic='{self.topic}', start='{self.start_time}')>"
