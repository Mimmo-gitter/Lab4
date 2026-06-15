"""
University Management System — Console UI
Provides an interactive menu to demonstrate all system features:
  Task 1 – Database schema (CRUD for all 5 tables)
  Task 2 – API simulation (service layer calls that mirror the REST API)
  Task 3 – Caching (view stats, warm/invalidate caches)
  Task 4 – Transactions (atomic multi-step operations)
"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime
from typing import Any, Callable

# ── pretty tables ────────────────────────────────────────────────────────────
try:
    from tabulate import tabulate
    HAS_TABULATE = True
except ImportError:
    HAS_TABULATE = False

# ── project imports ──────────────────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models import Base, engine, SessionLocal
from app.models import Student, Teacher, Course, Lesson, Grade
from app.services import (
    StudentService, TeacherService, CourseService,
    LessonService, GradeService, TransactionService,
    NotFoundError, DuplicateError, BusinessRuleError,
)
from app.cache import courses_cache, grades_cache, students_cache
from app.seed import seed


# ════════════════════════════════════════════════════════════════════════════
# Helpers
# ════════════════════════════════════════════════════════════════════════════

DIVIDER = "─" * 64
BOLD = "\033[1m"
RESET = "\033[0m"
GREEN = "\033[92m"
RED = "\033[91m"
CYAN = "\033[96m"
YELLOW = "\033[93m"


def clear():
    os.system("cls" if os.name == "nt" else "clear")


def header(title: str):
    print(f"\n{CYAN}{BOLD}{'═' * 64}{RESET}")
    print(f"{CYAN}{BOLD}  {title}{RESET}")
    print(f"{CYAN}{'═' * 64}{RESET}")


def success(msg: str):
    print(f"{GREEN}✓ {msg}{RESET}")


def error(msg: str):
    print(f"{RED}✗ {msg}{RESET}")


def info(msg: str):
    print(f"{YELLOW}  {msg}{RESET}")


def table(rows: list[list], headers: list[str]):
    if not rows:
        info("(no records found)")
        return
    if HAS_TABULATE:
        print(tabulate(rows, headers=headers, tablefmt="rounded_outline"))
    else:
        # fallback: fixed-width
        widths = [max(len(str(r[i])) for r in [headers] + rows) for i in range(len(headers))]
        fmt = "  ".join(f"{{:<{w}}}" for w in widths)
        print(fmt.format(*headers))
        print("  ".join("-" * w for w in widths))
        for row in rows:
            print(fmt.format(*[str(c) for c in row]))


def prompt(msg: str, default: str = "") -> str:
    val = input(f"  {msg}" + (f" [{default}]" if default else "") + ": ").strip()
    return val or default


def prompt_int(msg: str, default: int | None = None) -> int:
    while True:
        raw = prompt(msg, str(default) if default is not None else "")
        try:
            return int(raw)
        except ValueError:
            error("Please enter a valid integer.")


def prompt_float(msg: str, default: float | None = None) -> float:
    while True:
        raw = prompt(msg, str(default) if default is not None else "")
        try:
            return float(raw)
        except ValueError:
            error("Please enter a valid number.")


def pause():
    input(f"\n  {BOLD}Press Enter to continue…{RESET}")


def db_session():
    return SessionLocal()


# ════════════════════════════════════════════════════════════════════════════
# STUDENTS
# ════════════════════════════════════════════════════════════════════════════

def menu_students():
    while True:
        header("STUDENTS")
        print("  1. List all students")
        print("  2. View student (with grades)")
        print("  3. Add student")
        print("  4. Update student")
        print("  5. Delete student")
        print("  0. Back")
        choice = prompt("Choice")

        if choice == "1":
            _list_students()
        elif choice == "2":
            _view_student()
        elif choice == "3":
            _add_student()
        elif choice == "4":
            _update_student()
        elif choice == "5":
            _delete_student()
        elif choice == "0":
            return
        else:
            error("Invalid option.")
        pause()


def _list_students():
    header("All Students")
    with db_session() as db:
        students = StudentService(db).get_all(per_page=50)
    rows = [[s.id, s.full_name, s.email, s.major or "—", s.enrollment_year] for s in students]
    table(rows, ["ID", "Name", "Email", "Major", "Year"])


def _view_student():
    sid = prompt_int("Student ID")
    try:
        with db_session() as db:
            svc = StudentService(db)
            s = svc.get_with_grades(sid)
            avg = GradeService(db).average_for_student(sid)
        header(f"Student: {s.full_name}")
        info(f"Email: {s.email}  |  Major: {s.major}  |  Enrolled: {s.enrollment_year}")
        info(f"Average grade: {avg if avg is not None else 'N/A'}")
        if s.grades:
            rows = [[g.id, g.course.name if g.course else g.course_id,
                     g.value, g.letter_grade, g.grade_type,
                     g.graded_on] for g in s.grades]
            table(rows, ["GradeID", "Course", "Value", "Letter", "Type", "Date"])
        else:
            info("No grades recorded.")
    except NotFoundError as e:
        error(str(e))


def _add_student():
    header("Add Student")
    first = prompt("First name")
    last = prompt("Last name")
    email = prompt("Email")
    year = prompt_int("Enrollment year", date.today().year)
    major = prompt("Major (optional)")
    if not first or not last or not email:
        error("First name, last name, and email are required.")
        return
    try:
        with db_session() as db:
            s = StudentService(db).create(
                first_name=first, last_name=last, email=email,
                enrollment_year=year, major=major or None,
            )
            db.commit()
        success(f"Student created: {s.full_name} (id={s.id})")
    except (DuplicateError, Exception) as e:
        error(str(e))


def _update_student():
    sid = prompt_int("Student ID to update")
    try:
        with db_session() as db:
            s = StudentService(db).get_by_id(sid)
        header(f"Update Student: {s.full_name}")
        info("Leave blank to keep current value.")
        fields: dict = {}
        first = prompt(f"First name [{s.first_name}]")
        if first:
            fields["first_name"] = first
        last = prompt(f"Last name [{s.last_name}]")
        if last:
            fields["last_name"] = last
        major = prompt(f"Major [{s.major or ''}]")
        if major:
            fields["major"] = major
        if not fields:
            info("Nothing changed.")
            return
        with db_session() as db:
            StudentService(db).update(sid, **fields)
            db.commit()
        success("Student updated.")
    except NotFoundError as e:
        error(str(e))


def _delete_student():
    sid = prompt_int("Student ID to delete")
    try:
        with db_session() as db:
            s = StudentService(db).get_by_id(sid)
        confirm = prompt(f"Delete '{s.full_name}' and all their grades? (yes/no)", "no")
        if confirm.lower() != "yes":
            info("Cancelled.")
            return
        with db_session() as db:
            StudentService(db).delete(sid)
            db.commit()
        success(f"Student {sid} deleted.")
    except NotFoundError as e:
        error(str(e))


# ════════════════════════════════════════════════════════════════════════════
# TEACHERS
# ════════════════════════════════════════════════════════════════════════════

def menu_teachers():
    while True:
        header("TEACHERS")
        print("  1. List all teachers")
        print("  2. Add teacher")
        print("  3. Update teacher")
        print("  4. Delete teacher (unlinks courses)")
        print("  0. Back")
        choice = prompt("Choice")
        if choice == "1":
            _list_teachers()
        elif choice == "2":
            _add_teacher()
        elif choice == "3":
            _update_teacher()
        elif choice == "4":
            _delete_teacher()
        elif choice == "0":
            return
        else:
            error("Invalid option.")
        pause()


def _list_teachers():
    header("All Teachers")
    with db_session() as db:
        teachers = TeacherService(db).get_all()
    rows = [[t.id, t.full_name, t.email, t.department or "—", t.title or "—"] for t in teachers]
    table(rows, ["ID", "Name", "Email", "Department", "Title"])


def _add_teacher():
    header("Add Teacher")
    first = prompt("First name")
    last = prompt("Last name")
    email = prompt("Email")
    dept = prompt("Department (optional)")
    title = prompt("Title (optional)")
    if not first or not last or not email:
        error("First name, last name, and email are required.")
        return
    try:
        with db_session() as db:
            t = TeacherService(db).create(
                first_name=first, last_name=last, email=email,
                department=dept or None, title=title or None,
            )
            db.commit()
        success(f"Teacher created: {t.full_name} (id={t.id})")
    except DuplicateError as e:
        error(str(e))


def _update_teacher():
    tid = prompt_int("Teacher ID to update")
    try:
        with db_session() as db:
            t = TeacherService(db).get_by_id(tid)
        header(f"Update Teacher: {t.full_name}")
        fields: dict = {}
        dept = prompt(f"Department [{t.department or ''}]")
        if dept:
            fields["department"] = dept
        title = prompt(f"Title [{t.title or ''}]")
        if title:
            fields["title"] = title
        if not fields:
            info("Nothing changed.")
            return
        with db_session() as db:
            TeacherService(db).update(tid, **fields)
            db.commit()
        success("Teacher updated.")
    except NotFoundError as e:
        error(str(e))


def _delete_teacher():
    tid = prompt_int("Teacher ID to delete")
    try:
        with db_session() as db:
            t = TeacherService(db).get_by_id(tid)
        confirm = prompt(f"Delete '{t.full_name}'? Their courses will be unlinked. (yes/no)", "no")
        if confirm.lower() != "yes":
            info("Cancelled.")
            return
        with db_session() as db:
            TeacherService(db).delete(tid)
            db.commit()
        success(f"Teacher {tid} deleted; courses unlinked.")
    except NotFoundError as e:
        error(str(e))


# ════════════════════════════════════════════════════════════════════════════
# COURSES
# ════════════════════════════════════════════════════════════════════════════

def menu_courses():
    while True:
        header("COURSES")
        print("  1. List all courses")
        print("  2. View course (grades + lessons)")
        print("  3. Add course")
        print("  4. Update course")
        print("  5. Delete course (cascades lessons & grades)")
        print("  6. Add lesson to course")
        print("  0. Back")
        choice = prompt("Choice")
        if choice == "1":
            _list_courses()
        elif choice == "2":
            _view_course()
        elif choice == "3":
            _add_course()
        elif choice == "4":
            _update_course()
        elif choice == "5":
            _delete_course()
        elif choice == "6":
            _add_lesson()
        elif choice == "0":
            return
        else:
            error("Invalid option.")
        pause()


def _list_courses():
    header("All Courses")
    with db_session() as db:
        courses = CourseService(db).get_all(per_page=50)
    rows = [[c.id, c.code, c.name, c.credits,
             c.max_students or "∞",
             c.teacher.full_name if c.teacher else "—"] for c in courses]
    table(rows, ["ID", "Code", "Name", "Credits", "Max", "Teacher"])


def _view_course():
    cid = prompt_int("Course ID")
    try:
        with db_session() as db:
            c = CourseService(db).get_by_id(cid)
            grades = GradeService(db).get_for_course(cid)
            avg = GradeService(db).average_for_course(cid)
            lessons = LessonService(db).get_by_course(cid)
        header(f"Course: {c.code} – {c.name}")
        info(f"Credits: {c.credits}  |  Teacher: {c.teacher.full_name if c.teacher else 'N/A'}")
        info(f"Average grade: {avg if avg is not None else 'N/A'}")

        print(f"\n{BOLD}  Grades ({len(grades)}):{RESET}")
        if grades:
            rows = [[g.id, g.student.full_name if g.student else g.student_id,
                     g.value, g.letter_grade, g.grade_type] for g in grades]
            table(rows, ["GradeID", "Student", "Value", "Letter", "Type"])
        else:
            info("No grades.")

        print(f"\n{BOLD}  Lessons ({len(lessons)}):{RESET}")
        if lessons:
            rows = [[l.id, l.topic, l.start_time.strftime("%Y-%m-%d %H:%M"),
                     l.room or "—", l.lesson_type] for l in lessons]
            table(rows, ["ID", "Topic", "Start", "Room", "Type"])
        else:
            info("No lessons.")
    except NotFoundError as e:
        error(str(e))


def _add_course():
    header("Add Course")
    code = prompt("Course code (e.g. CS102)")
    name = prompt("Course name")
    credits = prompt_int("Credits", 3)
    desc = prompt("Description (optional)")
    max_s = prompt("Max students (leave blank for unlimited)")
    _list_teachers()
    tid_raw = prompt("Teacher ID (leave blank for none)")
    if not code or not name:
        error("Code and name are required.")
        return
    try:
        with db_session() as db:
            c = CourseService(db).create(
                code=code, name=name, credits=credits,
                description=desc or None,
                max_students=int(max_s) if max_s else None,
                teacher_id=int(tid_raw) if tid_raw else None,
            )
            db.commit()
        success(f"Course created: {c.code} – {c.name} (id={c.id})")
    except (DuplicateError, NotFoundError, BusinessRuleError) as e:
        error(str(e))


def _update_course():
    cid = prompt_int("Course ID to update")
    try:
        with db_session() as db:
            c = CourseService(db).get_by_id(cid)
        header(f"Update Course: {c.code}")
        fields: dict = {}
        name = prompt(f"Name [{c.name}]")
        if name:
            fields["name"] = name
        credits = prompt(f"Credits [{c.credits}]")
        if credits:
            fields["credits"] = int(credits)
        max_s = prompt(f"Max students [{c.max_students or '∞'}]")
        if max_s and max_s != "∞":
            fields["max_students"] = int(max_s)
        if not fields:
            info("Nothing changed.")
            return
        with db_session() as db:
            CourseService(db).update(cid, **fields)
            db.commit()
        success("Course updated.")
    except (NotFoundError, ValueError) as e:
        error(str(e))


def _delete_course():
    cid = prompt_int("Course ID to delete")
    try:
        with db_session() as db:
            c = CourseService(db).get_by_id(cid)
        confirm = prompt(
            f"Delete '{c.name}' and ALL its lessons & grades? (yes/no)", "no"
        )
        if confirm.lower() != "yes":
            info("Cancelled.")
            return
        with db_session() as db:
            CourseService(db).delete(cid)
            db.commit()
        success(f"Course {cid} deleted.")
    except NotFoundError as e:
        error(str(e))


def _add_lesson():
    _list_courses()
    cid = prompt_int("Course ID")
    topic = prompt("Lesson topic")
    start_raw = prompt("Start time (YYYY-MM-DD HH:MM)", "2025-09-01 09:00")
    end_raw = prompt("End time (YYYY-MM-DD HH:MM, optional)")
    room = prompt("Room (optional)")
    ltype = prompt("Type (lecture/lab/seminar)", "lecture")
    try:
        start_dt = datetime.strptime(start_raw, "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(end_raw, "%Y-%m-%d %H:%M") if end_raw else None
        with db_session() as db:
            lesson = LessonService(db).create(
                course_id=cid, topic=topic, start_time=start_dt,
                end_time=end_dt, room=room or None, lesson_type=ltype,
            )
            db.commit()
        success(f"Lesson created (id={lesson.id}): '{lesson.topic}'")
    except (NotFoundError, BusinessRuleError, ValueError) as e:
        error(str(e))


# ════════════════════════════════════════════════════════════════════════════
# GRADES
# ════════════════════════════════════════════════════════════════════════════

def menu_grades():
    while True:
        header("GRADES")
        print("  1. Assign grade")
        print("  2. Bulk assign grades (transaction demo)")
        print("  3. Update grade value")
        print("  4. Delete grade")
        print("  5. Grades for a student")
        print("  6. Grades for a course")
        print("  0. Back")
        choice = prompt("Choice")
        if choice == "1":
            _assign_grade()
        elif choice == "2":
            _bulk_assign()
        elif choice == "3":
            _update_grade()
        elif choice == "4":
            _delete_grade()
        elif choice == "5":
            sid = prompt_int("Student ID")
            _show_student_grades(sid)
        elif choice == "6":
            cid = prompt_int("Course ID")
            _show_course_grades(cid)
        elif choice == "0":
            return
        else:
            error("Invalid option.")
        pause()


def _assign_grade():
    header("Assign Grade")
    _list_students()
    sid = prompt_int("Student ID")
    _list_courses()
    cid = prompt_int("Course ID")
    value = prompt_float("Grade value (0–100)")
    gtype = prompt("Grade type (final/midterm/quiz)", "final")
    notes = prompt("Notes (optional)")
    try:
        with db_session() as db:
            g = GradeService(db).assign(
                student_id=sid, course_id=cid, value=value,
                grade_type=gtype, notes=notes or None,
            )
            db.commit()
        success(f"Grade assigned (id={g.id}): {value} → {g.letter_grade}")
    except (NotFoundError, DuplicateError, BusinessRuleError) as e:
        error(str(e))


def _bulk_assign():
    """Demonstrate atomic bulk grade assignment (Task 4)."""
    header("Bulk Assign Grades — Atomic Transaction")
    info("Enter multiple grades. They are committed atomically (all or nothing).")
    _list_students()
    _list_courses()

    assignments = []
    while True:
        sid_raw = prompt("Student ID (blank to finish)")
        if not sid_raw:
            break
        cid_raw = prompt("Course ID")
        val_raw = prompt("Value")
        gtype = prompt("Type", "final")
        try:
            assignments.append({
                "student_id": int(sid_raw),
                "course_id": int(cid_raw),
                "value": float(val_raw),
                "grade_type": gtype,
            })
            info(f"  Added: student={sid_raw} course={cid_raw} value={val_raw}")
        except ValueError:
            error("Invalid input; skipping this entry.")

    if not assignments:
        info("No entries. Cancelled.")
        return

    info(f"Attempting to commit {len(assignments)} grades atomically...")
    try:
        with db_session() as db:
            grades = GradeService(db).bulk_assign(assignments)
            db.commit()
        success(f"Bulk commit succeeded: {len(grades)} grades saved.")
    except (DuplicateError, BusinessRuleError, NotFoundError) as e:
        error(f"Transaction rolled back: {e}")


def _update_grade():
    gid = prompt_int("Grade ID")
    new_val = prompt_float("New value (0–100)")
    try:
        with db_session() as db:
            g = GradeService(db).update_value(gid, new_val)
            db.commit()
        success(f"Grade {gid} updated to {g.value} ({g.letter_grade})")
    except (NotFoundError, BusinessRuleError) as e:
        error(str(e))


def _delete_grade():
    gid = prompt_int("Grade ID to delete")
    try:
        with db_session() as db:
            GradeService(db).delete(gid)
            db.commit()
        success(f"Grade {gid} deleted.")
    except NotFoundError as e:
        error(str(e))


def _show_student_grades(sid: int):
    try:
        with db_session() as db:
            grades = GradeService(db).get_for_student(sid)
            avg = GradeService(db).average_for_student(sid)
        header(f"Grades for Student {sid}")
        info(f"Average: {avg if avg is not None else 'N/A'}")
        rows = [[g.id, g.course.name if g.course else g.course_id,
                 g.value, g.letter_grade, g.grade_type, g.graded_on] for g in grades]
        table(rows, ["ID", "Course", "Value", "Letter", "Type", "Date"])
    except NotFoundError as e:
        error(str(e))


def _show_course_grades(cid: int):
    try:
        with db_session() as db:
            grades = GradeService(db).get_for_course(cid)
            avg = GradeService(db).average_for_course(cid)
        header(f"Grades for Course {cid}")
        info(f"Average: {avg if avg is not None else 'N/A'}")
        rows = [[g.id, g.student.full_name if g.student else g.student_id,
                 g.value, g.letter_grade, g.grade_type] for g in grades]
        table(rows, ["ID", "Student", "Value", "Letter", "Type"])
    except Exception as e:
        error(str(e))


# ════════════════════════════════════════════════════════════════════════════
# CACHE (Task 3)
# ════════════════════════════════════════════════════════════════════════════

def menu_cache():
    while True:
        header("CACHE MANAGEMENT  (Task 3)")
        print("  1. View cache statistics")
        print("  2. Warm courses cache")
        print("  3. Warm grades cache for a student")
        print("  4. Invalidate courses cache")
        print("  5. Invalidate grades cache")
        print("  6. Clear ALL caches")
        print("  7. Demonstrate cache hit (repeat course list)")
        print("  0. Back")
        choice = prompt("Choice")
        if choice == "1":
            _show_cache_stats()
        elif choice == "2":
            _warm_courses_cache()
        elif choice == "3":
            _warm_grades_cache()
        elif choice == "4":
            n = courses_cache.invalidate_prefix("courses")
            success(f"Courses cache invalidated ({n} keys removed).")
        elif choice == "5":
            n = grades_cache.invalidate_prefix("grades")
            success(f"Grades cache invalidated ({n} keys removed).")
        elif choice == "6":
            courses_cache.clear()
            grades_cache.clear()
            students_cache.clear()
            success("All caches cleared.")
        elif choice == "7":
            _demo_cache_hit()
        elif choice == "0":
            return
        else:
            error("Invalid option.")
        pause()


def _show_cache_stats():
    header("Cache Statistics")
    for name, cache in [("Courses", courses_cache),
                        ("Grades", grades_cache),
                        ("Students", students_cache)]:
        s = cache.stats
        print(f"\n  {BOLD}{name} Cache:{RESET}")
        info(f"  Size: {s['size']} entries")
        info(f"  Hits: {s['hits']}  Misses: {s['misses']}  "
             f"Hit rate: {s['hit_rate_pct']}%")
        info(f"  Sets: {s['sets']}  Evictions: {s['evictions']}  "
             f"Invalidations: {s['invalidations']}")


def _warm_courses_cache():
    info("Fetching all courses (miss expected)…")
    with db_session() as db:
        courses = CourseService(db).get_all(per_page=50)
    info(f"Loaded {len(courses)} courses into cache.")
    info("Fetching again (hit expected)…")
    with db_session() as db:
        courses = CourseService(db).get_all(per_page=50)
    stats = courses_cache.stats
    success(f"Cache hit rate: {stats['hit_rate_pct']}%  (hits={stats['hits']})")


def _warm_grades_cache():
    sid = prompt_int("Student ID")
    info(f"Fetching grades for student {sid} (miss expected)…")
    with db_session() as db:
        grades = GradeService(db).get_for_student(sid)
    info(f"Loaded {len(grades)} grades into cache.")
    info("Fetching again (hit expected)…")
    with db_session() as db:
        grades = GradeService(db).get_for_student(sid)
    stats = grades_cache.stats
    success(f"Cache hit rate: {stats['hit_rate_pct']}%  (hits={stats['hits']})")


def _demo_cache_hit():
    import time
    header("Cache Hit Demonstration")
    info("First fetch (cold cache)…")
    courses_cache.clear()
    t0 = time.perf_counter()
    with db_session() as db:
        CourseService(db).get_all(per_page=50)
    cold_ms = (time.perf_counter() - t0) * 1000

    info("Second fetch (warm cache)…")
    t0 = time.perf_counter()
    with db_session() as db:
        CourseService(db).get_all(per_page=50)
    warm_ms = (time.perf_counter() - t0) * 1000

    print(f"\n  Cold: {cold_ms:.2f} ms")
    print(f"  Warm: {warm_ms:.2f} ms")
    if warm_ms < cold_ms:
        success(f"Cache is {cold_ms / max(warm_ms, 0.001):.1f}× faster!")
    else:
        info("Timings similar (DB is local/fast; cache advantage is bigger on remote DBs).")


# ════════════════════════════════════════════════════════════════════════════
# TRANSACTIONS (Task 4)
# ════════════════════════════════════════════════════════════════════════════

def menu_transactions():
    while True:
        header("TRANSACTIONS  (Task 4)")
        print("  1. Enroll student + assign initial grade  (atomic)")
        print("  2. Transfer student between courses       (atomic)")
        print("  3. Delete course with full cleanup        (atomic)")
        print("  4. Bulk grade assignment                  (atomic, in Grades menu too)")
        print("  0. Back")
        choice = prompt("Choice")
        if choice == "1":
            _tx_enroll()
        elif choice == "2":
            _tx_transfer()
        elif choice == "3":
            _tx_delete_course()
        elif choice == "4":
            _bulk_assign()
        elif choice == "0":
            return
        else:
            error("Invalid option.")
        pause()


def _tx_enroll():
    header("Atomic: Enroll Student + Initial Grade")
    info("Both the verification and grade insertion happen in a single transaction.")
    _list_students()
    sid = prompt_int("Student ID")
    _list_courses()
    cid = prompt_int("Course ID")
    initial = prompt_float("Initial grade value", 0.0)
    try:
        with db_session() as db:
            result = TransactionService(db).enroll_student_with_initial_grade(
                student_id=sid, course_id=cid, initial_value=initial,
            )
            db.commit()
        success(
            f"Enrolled {result['student'].full_name} in '{result['course'].name}' "
            f"with grade {result['grade'].value}"
        )
    except (NotFoundError, DuplicateError, BusinessRuleError) as e:
        error(f"Transaction rolled back: {e}")


def _tx_transfer():
    header("Atomic: Transfer Student Between Courses")
    info("Deletes old grade and inserts new grade atomically.")
    _list_students()
    sid = prompt_int("Student ID")
    _list_courses()
    from_cid = prompt_int("From Course ID")
    to_cid = prompt_int("To Course ID")
    try:
        with db_session() as db:
            result = TransactionService(db).transfer_student_course(
                student_id=sid, from_course_id=from_cid, to_course_id=to_cid,
            )
            db.commit()
        success(
            f"Transfer complete. New grade id={result['new_grade'].id} "
            f"value={result['new_grade'].value}"
        )
    except (NotFoundError, DuplicateError) as e:
        error(f"Transaction rolled back: {e}")


def _tx_delete_course():
    header("Atomic: Delete Course with Full Cleanup")
    info("Deletes lessons and grades first, then the course, all in one transaction.")
    _list_courses()
    cid = prompt_int("Course ID")
    confirm = prompt("Confirm deletion of course + all related data? (yes/no)", "no")
    if confirm.lower() != "yes":
        info("Cancelled.")
        return
    try:
        with db_session() as db:
            result = TransactionService(db).delete_course_with_cleanup(cid)
            db.commit()
        success(
            f"Course '{result['course_name']}' deleted. "
            f"Removed {result['lessons_deleted']} lessons and "
            f"{result['grades_deleted']} grades atomically."
        )
    except NotFoundError as e:
        error(f"Transaction rolled back: {e}")


# ════════════════════════════════════════════════════════════════════════════
# API DEMO (Task 2)
# ════════════════════════════════════════════════════════════════════════════

def menu_api():
    header("API ENDPOINTS  (Task 2)")
    info("The REST API is implemented in app/api/__init__.py")
    info("Run `python main.py api` to start the Flask server.")
    print()

    endpoints = [
        ("GET",    "/api/students/",                 "List students (paginated, cached)"),
        ("GET",    "/api/students/{id}",              "Get student by ID"),
        ("POST",   "/api/students/",                  "Create student"),
        ("PATCH",  "/api/students/{id}",              "Update student"),
        ("DELETE", "/api/students/{id}",              "Delete student + grades"),
        ("GET",    "/api/students/{id}/grades",       "Student's grades + average"),
        ("GET",    "/api/teachers/",                  "List teachers (cached)"),
        ("POST",   "/api/teachers/",                  "Create teacher"),
        ("PATCH",  "/api/teachers/{id}",              "Update teacher"),
        ("DELETE", "/api/teachers/{id}",              "Delete, unlink courses (tx)"),
        ("GET",    "/api/courses/",                   "List courses (cached)"),
        ("GET",    "/api/courses/{id}",               "Get course (cached)"),
        ("POST",   "/api/courses/",                   "Create course"),
        ("PATCH",  "/api/courses/{id}",               "Update course"),
        ("DELETE", "/api/courses/{id}",               "Delete course (cascade)"),
        ("GET",    "/api/courses/{id}/grades",        "Course grades + average (cached)"),
        ("GET",    "/api/courses/{id}/lessons",       "Course lessons"),
        ("POST",   "/api/courses/{id}/lessons",       "Add lesson"),
        ("POST",   "/api/grades/",                    "Assign grade"),
        ("POST",   "/api/grades/bulk",                "Bulk assign (transaction)"),
        ("PATCH",  "/api/grades/{id}",                "Update grade"),
        ("DELETE", "/api/grades/{id}",                "Delete grade"),
        ("GET",    "/api/cache/stats",                "Cache statistics"),
        ("POST",   "/api/cache/clear",                "Clear cache (query: target=all|courses|…)"),
        ("POST",   "/api/transactions/enroll",        "Atomic enroll + grade"),
        ("POST",   "/api/transactions/transfer",      "Atomic course transfer"),
    ]
    table(endpoints, ["Method", "Endpoint", "Description"])
    pause()


# ════════════════════════════════════════════════════════════════════════════
# MAIN MENU
# ════════════════════════════════════════════════════════════════════════════

def main_menu():
    Base.metadata.create_all(bind=engine)
    with db_session() as db:
        seed(db)

    while True:
        clear()
        header("UNIVERSITY MANAGEMENT SYSTEM")
        print(f"  {BOLD}Task 1 – Database{RESET}")
        print("  1. Students")
        print("  2. Teachers")
        print("  3. Courses")
        print("  4. Grades")
        print()
        print(f"  {BOLD}Task 2 – API{RESET}")
        print("  5. API Endpoints Overview")
        print()
        print(f"  {BOLD}Task 3 – Caching{RESET}")
        print("  6. Cache Management")
        print()
        print(f"  {BOLD}Task 4 – Transactions{RESET}")
        print("  7. Transaction Demos")
        print()
        print("  0. Exit")
        print(DIVIDER)
        choice = prompt("Select option")

        if choice == "1":
            menu_students()
        elif choice == "2":
            menu_teachers()
        elif choice == "3":
            menu_courses()
        elif choice == "4":
            menu_grades()
        elif choice == "5":
            menu_api()
        elif choice == "6":
            menu_cache()
        elif choice == "7":
            menu_transactions()
        elif choice == "0":
            print("\n  Goodbye!\n")
            sys.exit(0)
        else:
            error("Invalid option.")
            pause()


if __name__ == "__main__":
    main_menu()
