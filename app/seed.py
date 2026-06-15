"""
Seed the database with realistic demo data.
Idempotent: checks if data already exists before inserting.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.orm import Session

from .models import Course, Grade, Lesson, Student, Teacher


def seed(db: Session) -> None:
    if db.query(Student).count() > 0:
        return  # Already seeded

    # Teachers
    teachers = [
        Teacher(first_name="Elena", last_name="Kovalenko", email="e.kovalenko@univ.edu",
                department="Computer Science", title="Professor"),
        Teacher(first_name="Mykola", last_name="Petrenko", email="m.petrenko@univ.edu",
                department="Mathematics", title="Associate Professor"),
        Teacher(first_name="Olha", last_name="Shevchenko", email="o.shevchenko@univ.edu",
                department="Physics", title="Lecturer"),
    ]
    db.add_all(teachers)
    db.flush()

    # Courses
    courses = [
        Course(code="CS101", name="Introduction to Programming", credits=4,
               description="Basics of Python programming", max_students=30,
               teacher_id=teachers[0].id),
        Course(code="CS201", name="Data Structures", credits=3,
               description="Arrays, linked lists, trees, graphs", max_students=25,
               teacher_id=teachers[0].id),
        Course(code="MATH101", name="Calculus I", credits=4,
               description="Limits, derivatives, integrals", max_students=40,
               teacher_id=teachers[1].id),
        Course(code="PHY101", name="Physics I", credits=3,
               description="Mechanics and thermodynamics", max_students=35,
               teacher_id=teachers[2].id),
        Course(code="CS301", name="Algorithms", credits=3,
               description="Algorithm design and complexity", max_students=20,
               teacher_id=teachers[0].id),
    ]
    db.add_all(courses)
    db.flush()

    # Lessons
    lessons = [
        Lesson(course_id=courses[0].id, topic="Variables and Types",
               start_time=datetime(2025, 2, 3, 9, 0), end_time=datetime(2025, 2, 3, 10, 30),
               room="A101", lesson_type="lecture"),
        Lesson(course_id=courses[0].id, topic="Control Flow",
               start_time=datetime(2025, 2, 10, 9, 0), end_time=datetime(2025, 2, 10, 10, 30),
               room="A101", lesson_type="lecture"),
        Lesson(course_id=courses[1].id, topic="Arrays and Complexity",
               start_time=datetime(2025, 2, 5, 11, 0), end_time=datetime(2025, 2, 5, 12, 30),
               room="B202", lesson_type="lecture"),
        Lesson(course_id=courses[2].id, topic="Limits",
               start_time=datetime(2025, 2, 6, 8, 0), end_time=datetime(2025, 2, 6, 9, 30),
               room="C303", lesson_type="lecture"),
    ]
    db.add_all(lessons)
    db.flush()

    # Students
    students = [
        Student(first_name="Anna", last_name="Bondarenko", email="a.bondarenko@student.edu",
                date_of_birth=date(2002, 5, 14), enrollment_year=2021, major="Computer Science"),
        Student(first_name="Ivan", last_name="Moroz", email="i.moroz@student.edu",
                date_of_birth=date(2001, 8, 22), enrollment_year=2020, major="Computer Science"),
        Student(first_name="Sofia", last_name="Kravchenko", email="s.kravchenko@student.edu",
                date_of_birth=date(2003, 1, 10), enrollment_year=2022, major="Mathematics"),
        Student(first_name="Dmytro", last_name="Lysenko", email="d.lysenko@student.edu",
                date_of_birth=date(2002, 11, 3), enrollment_year=2021, major="Physics"),
        Student(first_name="Yulia", last_name="Savchenko", email="y.savchenko@student.edu",
                date_of_birth=date(2003, 3, 27), enrollment_year=2022, major="Computer Science"),
    ]
    db.add_all(students)
    db.flush()

    # Grades
    grade_data = [
        (students[0], courses[0], 92.5, "final"),
        (students[0], courses[1], 88.0, "final"),
        (students[0], courses[2], 75.0, "midterm"),
        (students[1], courses[0], 78.5, "final"),
        (students[1], courses[1], 95.0, "final"),
        (students[1], courses[4], 85.0, "final"),
        (students[2], courses[2], 91.0, "final"),
        (students[2], courses[3], 67.5, "final"),
        (students[3], courses[3], 82.0, "final"),
        (students[3], courses[0], 60.0, "midterm"),
        (students[4], courses[0], 97.0, "final"),
        (students[4], courses[4], 88.5, "final"),
    ]
    for student, course, value, gtype in grade_data:
        db.add(Grade(student_id=student.id, course_id=course.id,
                     value=value, grade_type=gtype,
                     graded_on=date(2025, 6, 1)))

    db.commit()
    print("✓ Database seeded with demo data.")
