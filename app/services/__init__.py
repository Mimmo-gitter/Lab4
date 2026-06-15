"""
Service layer for the University Management System.

Each service class groups related operations.  All writes use explicit
SQLAlchemy transactions so that related DB mutations are atomic (Task 4).
Reads leverage the TTL cache layer (Task 3).
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

from sqlalchemy import func, select, update, delete
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from ..cache import (
    courses_cache,
    grades_cache,
    students_cache,
    make_cache_key,
)
from ..models import Course, Grade, Lesson, Student, Teacher

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class NotFoundError(Exception):
    pass


class DuplicateError(Exception):
    pass


class BusinessRuleError(Exception):
    pass


# ---------------------------------------------------------------------------
# StudentService
# ---------------------------------------------------------------------------

class StudentService:
    def __init__(self, db: Session):
        self.db = db

    # ---- reads ----

    def get_all(self, page: int = 1, per_page: int = 20) -> list[Student]:
        key = make_cache_key("students_list", page, per_page)
        cached = students_cache.get(key)
        if cached is not None:
            return cached
        students = (
            self.db.execute(
                select(Student)
                .order_by(Student.last_name, Student.first_name)
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
            .scalars()
            .all()
        )
        students_cache.set(key, students)
        return students

    def get_by_id(self, student_id: int) -> Student:
        key = make_cache_key("student", student_id)
        cached = students_cache.get(key)
        if cached is not None:
            return cached
        student = self.db.get(Student, student_id)
        if not student:
            raise NotFoundError(f"Student {student_id} not found")
        students_cache.set(key, student)
        return student

    def get_with_grades(self, student_id: int) -> Student:
        student = (
            self.db.execute(
                select(Student)
                .options(joinedload(Student.grades).joinedload(Grade.course))
                .where(Student.id == student_id)
            )
            .unique()
            .scalar_one_or_none()
        )
        if not student:
            raise NotFoundError(f"Student {student_id} not found")
        return student

    def count(self) -> int:
        return self.db.execute(select(func.count()).select_from(Student)).scalar_one()

    # ---- writes ----

    def create(
        self,
        first_name: str,
        last_name: str,
        email: str,
        enrollment_year: int,
        date_of_birth: Optional[date] = None,
        major: Optional[str] = None,
    ) -> Student:
        with self.db.begin_nested():
            try:
                student = Student(
                    first_name=first_name.strip(),
                    last_name=last_name.strip(),
                    email=email.strip().lower(),
                    enrollment_year=enrollment_year,
                    date_of_birth=date_of_birth,
                    major=major,
                )
                self.db.add(student)
                self.db.flush()
            except IntegrityError as exc:
                raise DuplicateError(f"Email '{email}' already registered") from exc
        students_cache.invalidate_prefix("students_list")
        logger.info("Created student id=%d name=%s", student.id, student.full_name)
        return student

    def update(self, student_id: int, **fields) -> Student:
        student = self.get_by_id(student_id)
        allowed = {"first_name", "last_name", "email", "enrollment_year", "date_of_birth", "major"}
        with self.db.begin_nested():
            for key, val in fields.items():
                if key in allowed and val is not None:
                    setattr(student, key, val.strip() if isinstance(val, str) else val)
            self.db.flush()
        students_cache.delete(make_cache_key("student", student_id))
        students_cache.invalidate_prefix("students_list")
        logger.info("Updated student id=%d", student_id)
        return student

    def delete(self, student_id: int) -> None:
        """
        Transaction: delete student AND all their grades atomically.
        Grades are cascade-deleted by the DB, but we explicitly flush to
        confirm before the outer commit.
        """
        student = self.get_by_id(student_id)
        with self.db.begin_nested():
            # Cascade delete removes grades automatically
            self.db.delete(student)
            self.db.flush()
        students_cache.delete(make_cache_key("student", student_id))
        students_cache.invalidate_prefix("students_list")
        grades_cache.invalidate_prefix(f"grades_student:{student_id}")
        logger.info("Deleted student id=%d", student_id)


# ---------------------------------------------------------------------------
# TeacherService
# ---------------------------------------------------------------------------

class TeacherService:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self) -> list[Teacher]:
        key = "teachers_all"
        cached = students_cache.get(key)
        if cached is not None:
            return cached
        teachers = (
            self.db.execute(
                select(Teacher).order_by(Teacher.last_name, Teacher.first_name)
            )
            .scalars()
            .all()
        )
        students_cache.set(key, teachers, ttl=300)
        return teachers

    def get_by_id(self, teacher_id: int) -> Teacher:
        teacher = self.db.get(Teacher, teacher_id)
        if not teacher:
            raise NotFoundError(f"Teacher {teacher_id} not found")
        return teacher

    def create(
        self,
        first_name: str,
        last_name: str,
        email: str,
        department: Optional[str] = None,
        title: Optional[str] = None,
    ) -> Teacher:
        with self.db.begin_nested():
            try:
                teacher = Teacher(
                    first_name=first_name.strip(),
                    last_name=last_name.strip(),
                    email=email.strip().lower(),
                    department=department,
                    title=title,
                )
                self.db.add(teacher)
                self.db.flush()
            except IntegrityError as exc:
                raise DuplicateError(f"Email '{email}' already registered") from exc
        students_cache.delete("teachers_all")
        return teacher

    def update(self, teacher_id: int, **fields) -> Teacher:
        teacher = self.get_by_id(teacher_id)
        allowed = {"first_name", "last_name", "email", "department", "title"}
        with self.db.begin_nested():
            for key, val in fields.items():
                if key in allowed and val is not None:
                    setattr(teacher, key, val.strip() if isinstance(val, str) else val)
            self.db.flush()
        students_cache.delete("teachers_all")
        return teacher

    def delete(self, teacher_id: int) -> None:
        """
        Transaction: unlink teacher from courses, then delete teacher.
        """
        teacher = self.get_by_id(teacher_id)
        with self.db.begin_nested():
            self.db.execute(
                update(Course)
                .where(Course.teacher_id == teacher_id)
                .values(teacher_id=None)
            )
            self.db.delete(teacher)
            self.db.flush()
        students_cache.delete("teachers_all")
        courses_cache.invalidate_prefix("courses")


# ---------------------------------------------------------------------------
# CourseService
# ---------------------------------------------------------------------------

class CourseService:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self, page: int = 1, per_page: int = 20) -> list[Course]:
        key = make_cache_key("courses_list", page, per_page)
        cached = courses_cache.get(key)
        if cached is not None:
            return cached
        courses = (
            self.db.execute(
                select(Course)
                .options(joinedload(Course.teacher))
                .order_by(Course.code)
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
            .unique()
            .scalars()
            .all()
        )
        courses_cache.set(key, courses)
        return courses

    def get_by_id(self, course_id: int) -> Course:
        key = make_cache_key("course", course_id)
        cached = courses_cache.get(key)
        if cached is not None:
            return cached
        course = (
            self.db.execute(
                select(Course)
                .options(joinedload(Course.teacher))
                .where(Course.id == course_id)
            )
            .unique()
            .scalar_one_or_none()
        )
        if not course:
            raise NotFoundError(f"Course {course_id} not found")
        courses_cache.set(key, course)
        return course

    def get_by_code(self, code: str) -> Course:
        course = (
            self.db.execute(
                select(Course)
                .options(joinedload(Course.teacher))
                .where(Course.code == code.upper())
            )
            .unique()
            .scalar_one_or_none()
        )
        if not course:
            raise NotFoundError(f"Course with code '{code}' not found")
        return course

    def count(self) -> int:
        return self.db.execute(select(func.count()).select_from(Course)).scalar_one()

    def create(
        self,
        code: str,
        name: str,
        credits: int = 3,
        description: Optional[str] = None,
        max_students: Optional[int] = None,
        teacher_id: Optional[int] = None,
    ) -> Course:
        if teacher_id:
            teacher = self.db.get(Teacher, teacher_id)
            if not teacher:
                raise NotFoundError(f"Teacher {teacher_id} not found")
        with self.db.begin_nested():
            try:
                course = Course(
                    code=code.strip().upper(),
                    name=name.strip(),
                    credits=credits,
                    description=description,
                    max_students=max_students,
                    teacher_id=teacher_id,
                )
                self.db.add(course)
                self.db.flush()
            except IntegrityError as exc:
                raise DuplicateError(f"Course code '{code}' already exists") from exc
        courses_cache.invalidate_prefix("courses")
        return course

    def update(self, course_id: int, **fields) -> Course:
        course = self.get_by_id(course_id)
        allowed = {"code", "name", "credits", "description", "max_students", "teacher_id"}
        with self.db.begin_nested():
            for key, val in fields.items():
                if key in allowed:
                    setattr(course, key, val)
            self.db.flush()
        courses_cache.delete(make_cache_key("course", course_id))
        courses_cache.invalidate_prefix("courses_list")
        return course

    def delete(self, course_id: int) -> None:
        """
        Transaction: delete course → cascades lessons + grades atomically.
        """
        course = self.get_by_id(course_id)
        with self.db.begin_nested():
            self.db.delete(course)
            self.db.flush()
        courses_cache.delete(make_cache_key("course", course_id))
        courses_cache.invalidate_prefix("courses_list")
        grades_cache.invalidate_prefix(f"grades_course:{course_id}")


# ---------------------------------------------------------------------------
# LessonService
# ---------------------------------------------------------------------------

class LessonService:
    def __init__(self, db: Session):
        self.db = db

    def get_by_course(self, course_id: int) -> list[Lesson]:
        return (
            self.db.execute(
                select(Lesson)
                .where(Lesson.course_id == course_id)
                .order_by(Lesson.start_time)
            )
            .scalars()
            .all()
        )

    def get_by_id(self, lesson_id: int) -> Lesson:
        lesson = self.db.get(Lesson, lesson_id)
        if not lesson:
            raise NotFoundError(f"Lesson {lesson_id} not found")
        return lesson

    def create(
        self,
        course_id: int,
        topic: str,
        start_time: datetime,
        end_time: Optional[datetime] = None,
        room: Optional[str] = None,
        lesson_type: str = "lecture",
    ) -> Lesson:
        course = self.db.get(Course, course_id)
        if not course:
            raise NotFoundError(f"Course {course_id} not found")
        if end_time and end_time <= start_time:
            raise BusinessRuleError("end_time must be after start_time")
        with self.db.begin_nested():
            lesson = Lesson(
                course_id=course_id,
                topic=topic.strip(),
                start_time=start_time,
                end_time=end_time,
                room=room,
                lesson_type=lesson_type,
            )
            self.db.add(lesson)
            self.db.flush()
        return lesson

    def delete(self, lesson_id: int) -> None:
        lesson = self.get_by_id(lesson_id)
        with self.db.begin_nested():
            self.db.delete(lesson)
            self.db.flush()


# ---------------------------------------------------------------------------
# GradeService
# ---------------------------------------------------------------------------

class GradeService:
    def __init__(self, db: Session):
        self.db = db

    def get_for_student(self, student_id: int) -> list[Grade]:
        key = make_cache_key("grades_student", student_id)
        cached = grades_cache.get(key)
        if cached is not None:
            return cached
        grades = (
            self.db.execute(
                select(Grade)
                .options(joinedload(Grade.course))
                .where(Grade.student_id == student_id)
                .order_by(Grade.graded_on.desc())
            )
            .unique()
            .scalars()
            .all()
        )
        grades_cache.set(key, grades)
        return grades

    def get_for_course(self, course_id: int) -> list[Grade]:
        key = make_cache_key("grades_course", course_id)
        cached = grades_cache.get(key)
        if cached is not None:
            return cached
        grades = (
            self.db.execute(
                select(Grade)
                .options(joinedload(Grade.student))
                .where(Grade.course_id == course_id)
                .order_by(Grade.value.desc())
            )
            .unique()
            .scalars()
            .all()
        )
        grades_cache.set(key, grades)
        return grades

    def get_by_id(self, grade_id: int) -> Grade:
        grade = self.db.get(Grade, grade_id)
        if not grade:
            raise NotFoundError(f"Grade {grade_id} not found")
        return grade

    def assign(
        self,
        student_id: int,
        course_id: int,
        value: float,
        grade_type: str = "final",
        graded_on: Optional[date] = None,
        notes: Optional[str] = None,
    ) -> Grade:
        if not (0.0 <= value <= 100.0):
            raise BusinessRuleError("Grade value must be between 0 and 100")
        student = self.db.get(Student, student_id)
        if not student:
            raise NotFoundError(f"Student {student_id} not found")
        course = self.db.get(Course, course_id)
        if not course:
            raise NotFoundError(f"Course {course_id} not found")
        with self.db.begin_nested():
            try:
                grade = Grade(
                    student_id=student_id,
                    course_id=course_id,
                    value=value,
                    grade_type=grade_type,
                    graded_on=graded_on or date.today(),
                    notes=notes,
                )
                self.db.add(grade)
                self.db.flush()
            except IntegrityError as exc:
                raise DuplicateError(
                    f"Grade of type '{grade_type}' already exists for this student/course"
                ) from exc
        grades_cache.delete(make_cache_key("grades_student", student_id))
        grades_cache.delete(make_cache_key("grades_course", course_id))
        return grade

    def update_value(self, grade_id: int, new_value: float) -> Grade:
        if not (0.0 <= new_value <= 100.0):
            raise BusinessRuleError("Grade value must be between 0 and 100")
        grade = self.get_by_id(grade_id)
        with self.db.begin_nested():
            grade.value = new_value
            grade.graded_on = date.today()
            self.db.flush()
        grades_cache.delete(make_cache_key("grades_student", grade.student_id))
        grades_cache.delete(make_cache_key("grades_course", grade.course_id))
        return grade

    def delete(self, grade_id: int) -> None:
        grade = self.get_by_id(grade_id)
        student_id, course_id = grade.student_id, grade.course_id
        with self.db.begin_nested():
            self.db.delete(grade)
            self.db.flush()
        grades_cache.delete(make_cache_key("grades_student", student_id))
        grades_cache.delete(make_cache_key("grades_course", course_id))

    def bulk_assign(self, assignments: list[dict]) -> list[Grade]:
        """
        Transaction: assign multiple grades atomically.
        All succeed or all roll back (Task 4 — grouped operations).
        """
        created: list[Grade] = []
        with self.db.begin_nested():
            for data in assignments:
                value = data["value"]
                if not (0.0 <= value <= 100.0):
                    raise BusinessRuleError(
                        f"Invalid value {value} for student {data['student_id']}"
                    )
                try:
                    grade = Grade(
                        student_id=data["student_id"],
                        course_id=data["course_id"],
                        value=value,
                        grade_type=data.get("grade_type", "final"),
                        graded_on=data.get("graded_on") or date.today(),
                        notes=data.get("notes"),
                    )
                    self.db.add(grade)
                    self.db.flush()
                    created.append(grade)
                except IntegrityError as exc:
                    raise DuplicateError(
                        f"Duplicate grade for student {data['student_id']}"
                    ) from exc
        # Invalidate caches after successful commit
        for grade in created:
            grades_cache.delete(make_cache_key("grades_student", grade.student_id))
            grades_cache.delete(make_cache_key("grades_course", grade.course_id))
        return created

    def average_for_student(self, student_id: int) -> Optional[float]:
        result = self.db.execute(
            select(func.avg(Grade.value)).where(Grade.student_id == student_id)
        ).scalar()
        return round(result, 2) if result is not None else None

    def average_for_course(self, course_id: int) -> Optional[float]:
        result = self.db.execute(
            select(func.avg(Grade.value)).where(Grade.course_id == course_id)
        ).scalar()
        return round(result, 2) if result is not None else None


# ---------------------------------------------------------------------------
# TransactionService  (Task 4 — complex grouped transactions)
# ---------------------------------------------------------------------------

class TransactionService:
    """
    Demonstrates multi-step atomic transactions that group several
    operations and roll back everything on any failure.
    """

    def __init__(self, db: Session):
        self.db = db

    def enroll_student_with_initial_grade(
        self,
        student_id: int,
        course_id: int,
        initial_value: float = 0.0,
    ) -> dict:
        """
        Atomic: verify student + course exist, assign grade.
        Both writes happen in a single transaction.
        """
        with self.db.begin_nested():
            student = self.db.get(Student, student_id)
            if not student:
                raise NotFoundError(f"Student {student_id} not found")
            course = self.db.get(Course, course_id)
            if not course:
                raise NotFoundError(f"Course {course_id} not found")
            try:
                grade = Grade(
                    student_id=student_id,
                    course_id=course_id,
                    value=initial_value,
                    grade_type="initial",
                    graded_on=date.today(),
                )
                self.db.add(grade)
                self.db.flush()
            except IntegrityError as exc:
                raise DuplicateError("Student already enrolled") from exc
        grades_cache.delete(make_cache_key("grades_student", student_id))
        grades_cache.delete(make_cache_key("grades_course", course_id))
        return {"student": student, "course": course, "grade": grade}

    def transfer_student_course(
        self,
        student_id: int,
        from_course_id: int,
        to_course_id: int,
    ) -> dict:
        """
        Atomic: delete grade from old course, create grade in new course.
        If either step fails the whole transfer rolls back.
        """
        with self.db.begin_nested():
            old_grade = (
                self.db.execute(
                    select(Grade)
                    .where(
                        Grade.student_id == student_id,
                        Grade.course_id == from_course_id,
                    )
                )
                .scalar_one_or_none()
            )
            if not old_grade:
                raise NotFoundError("No grade found in source course")
            old_value = old_grade.value
            self.db.delete(old_grade)
            self.db.flush()
            try:
                new_grade = Grade(
                    student_id=student_id,
                    course_id=to_course_id,
                    value=old_value,
                    grade_type="transferred",
                    graded_on=date.today(),
                    notes=f"Transferred from course {from_course_id}",
                )
                self.db.add(new_grade)
                self.db.flush()
            except IntegrityError as exc:
                raise DuplicateError("Student already has a grade in target course") from exc
        for cid in (from_course_id, to_course_id):
            grades_cache.delete(make_cache_key("grades_course", cid))
        grades_cache.delete(make_cache_key("grades_student", student_id))
        return {"old_grade": old_grade, "new_grade": new_grade}

    def delete_course_with_cleanup(self, course_id: int) -> dict:
        """
        Atomic: delete all lessons + grades for a course, then delete the course.
        Grouped delete with full rollback on any failure.
        """
        with self.db.begin_nested():
            course = self.db.get(Course, course_id)
            if not course:
                raise NotFoundError(f"Course {course_id} not found")
            lesson_count = self.db.execute(
                delete(Lesson).where(Lesson.course_id == course_id)
            ).rowcount
            grade_count = self.db.execute(
                delete(Grade).where(Grade.course_id == course_id)
            ).rowcount
            self.db.delete(course)
            self.db.flush()
        courses_cache.delete(make_cache_key("course", course_id))
        courses_cache.invalidate_prefix("courses_list")
        grades_cache.invalidate_prefix(f"grades_course:{course_id}")
        return {
            "course_name": course.name,
            "lessons_deleted": lesson_count,
            "grades_deleted": grade_count,
        }
