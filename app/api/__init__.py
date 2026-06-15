"""
REST API for the University Management System (Task 2).

Blueprint-based Flask API.  All responses are JSON.
Error handling is centralised via Flask error handlers.
"""
from __future__ import annotations

from datetime import date, datetime
from http import HTTPStatus
from typing import Any

from flask import Blueprint, Flask, jsonify, request
from sqlalchemy.orm import Session

from ..cache import courses_cache, grades_cache, students_cache
from ..models import Base, engine, SessionLocal
from ..services import (
    BusinessRuleError,
    CourseService,
    DuplicateError,
    GradeService,
    LessonService,
    NotFoundError,
    StudentService,
    TeacherService,
    TransactionService,
)

# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app() -> Flask:
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = False

    Base.metadata.create_all(bind=engine)

    # Register blueprints
    app.register_blueprint(students_bp)
    app.register_blueprint(teachers_bp)
    app.register_blueprint(courses_bp)
    app.register_blueprint(grades_bp)
    app.register_blueprint(cache_bp)
    app.register_blueprint(transactions_bp)

    # Central error handlers
    @app.errorhandler(NotFoundError)
    def handle_not_found(exc):
        return jsonify({"error": str(exc)}), HTTPStatus.NOT_FOUND

    @app.errorhandler(DuplicateError)
    def handle_duplicate(exc):
        return jsonify({"error": str(exc)}), HTTPStatus.CONFLICT

    @app.errorhandler(BusinessRuleError)
    def handle_business(exc):
        return jsonify({"error": str(exc)}), HTTPStatus.UNPROCESSABLE_ENTITY

    @app.errorhandler(ValueError)
    def handle_value(exc):
        return jsonify({"error": str(exc)}), HTTPStatus.BAD_REQUEST

    return app


# ---------------------------------------------------------------------------
# DB session helper
# ---------------------------------------------------------------------------

def get_session() -> Session:
    return SessionLocal()


def ok(data: Any, status: int = HTTPStatus.OK):
    return jsonify(data), status


# ---------------------------------------------------------------------------
# Serialisers (lightweight — no extra lib required)
# ---------------------------------------------------------------------------

def student_dict(s) -> dict:
    return {
        "id": s.id,
        "first_name": s.first_name,
        "last_name": s.last_name,
        "full_name": s.full_name,
        "email": s.email,
        "major": s.major,
        "enrollment_year": s.enrollment_year,
    }


def teacher_dict(t) -> dict:
    return {
        "id": t.id,
        "first_name": t.first_name,
        "last_name": t.last_name,
        "full_name": t.full_name,
        "email": t.email,
        "department": t.department,
        "title": t.title,
    }


def course_dict(c, detail: bool = False) -> dict:
    d = {
        "id": c.id,
        "code": c.code,
        "name": c.name,
        "credits": c.credits,
        "max_students": c.max_students,
        "teacher": teacher_dict(c.teacher) if c.teacher else None,
    }
    if detail:
        d["description"] = c.description
    return d


def grade_dict(g) -> dict:
    return {
        "id": g.id,
        "student_id": g.student_id,
        "course_id": g.course_id,
        "value": g.value,
        "letter": g.letter_grade,
        "grade_type": g.grade_type,
        "graded_on": g.graded_on.isoformat() if g.graded_on else None,
        "notes": g.notes,
    }


def lesson_dict(l) -> dict:
    return {
        "id": l.id,
        "course_id": l.course_id,
        "topic": l.topic,
        "start_time": l.start_time.isoformat(),
        "end_time": l.end_time.isoformat() if l.end_time else None,
        "room": l.room,
        "lesson_type": l.lesson_type,
    }


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------

students_bp = Blueprint("students", __name__, url_prefix="/api/students")


@students_bp.route("/", methods=["GET"])
def list_students():
    page = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 20)), 100)
    with get_session() as db:
        svc = StudentService(db)
        students = svc.get_all(page=page, per_page=per_page)
        total = svc.count()
    return ok({"data": [student_dict(s) for s in students], "total": total, "page": page})


@students_bp.route("/<int:student_id>", methods=["GET"])
def get_student(student_id: int):
    with get_session() as db:
        s = StudentService(db).get_by_id(student_id)
        return ok(student_dict(s))


@students_bp.route("/", methods=["POST"])
def create_student():
    data = request.get_json(force=True)
    required = ("first_name", "last_name", "email", "enrollment_year")
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), HTTPStatus.BAD_REQUEST
    with get_session() as db:
        s = StudentService(db).create(
            first_name=data["first_name"],
            last_name=data["last_name"],
            email=data["email"],
            enrollment_year=int(data["enrollment_year"]),
            major=data.get("major"),
        )
        db.commit()
        return ok(student_dict(s), HTTPStatus.CREATED)


@students_bp.route("/<int:student_id>", methods=["PATCH"])
def update_student(student_id: int):
    data = request.get_json(force=True)
    with get_session() as db:
        s = StudentService(db).update(student_id, **data)
        db.commit()
        return ok(student_dict(s))


@students_bp.route("/<int:student_id>", methods=["DELETE"])
def delete_student(student_id: int):
    with get_session() as db:
        StudentService(db).delete(student_id)
        db.commit()
        return ok({"message": f"Student {student_id} deleted"})


@students_bp.route("/<int:student_id>/grades", methods=["GET"])
def student_grades(student_id: int):
    with get_session() as db:
        grades = GradeService(db).get_for_student(student_id)
        avg = GradeService(db).average_for_student(student_id)
        return ok({"data": [grade_dict(g) for g in grades], "average": avg})


# ---------------------------------------------------------------------------
# Teachers
# ---------------------------------------------------------------------------

teachers_bp = Blueprint("teachers", __name__, url_prefix="/api/teachers")


@teachers_bp.route("/", methods=["GET"])
def list_teachers():
    with get_session() as db:
        teachers = TeacherService(db).get_all()
        return ok({"data": [teacher_dict(t) for t in teachers]})


@teachers_bp.route("/<int:teacher_id>", methods=["GET"])
def get_teacher(teacher_id: int):
    with get_session() as db:
        t = TeacherService(db).get_by_id(teacher_id)
        return ok(teacher_dict(t))


@teachers_bp.route("/", methods=["POST"])
def create_teacher():
    data = request.get_json(force=True)
    required = ("first_name", "last_name", "email")
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), HTTPStatus.BAD_REQUEST
    with get_session() as db:
        t = TeacherService(db).create(**{k: data[k] for k in required},
                                      department=data.get("department"),
                                      title=data.get("title"))
        db.commit()
        return ok(teacher_dict(t), HTTPStatus.CREATED)


@teachers_bp.route("/<int:teacher_id>", methods=["PATCH"])
def update_teacher(teacher_id: int):
    data = request.get_json(force=True)
    with get_session() as db:
        t = TeacherService(db).update(teacher_id, **data)
        db.commit()
        return ok(teacher_dict(t))


@teachers_bp.route("/<int:teacher_id>", methods=["DELETE"])
def delete_teacher(teacher_id: int):
    with get_session() as db:
        TeacherService(db).delete(teacher_id)
        db.commit()
        return ok({"message": f"Teacher {teacher_id} deleted"})


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------

courses_bp = Blueprint("courses", __name__, url_prefix="/api/courses")


@courses_bp.route("/", methods=["GET"])
def list_courses():
    page = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 20)), 100)
    with get_session() as db:
        svc = CourseService(db)
        courses = svc.get_all(page=page, per_page=per_page)
        total = svc.count()
        return ok({"data": [course_dict(c) for c in courses], "total": total, "page": page})


@courses_bp.route("/<int:course_id>", methods=["GET"])
def get_course(course_id: int):
    with get_session() as db:
        c = CourseService(db).get_by_id(course_id)
        return ok(course_dict(c, detail=True))


@courses_bp.route("/", methods=["POST"])
def create_course():
    data = request.get_json(force=True)
    required = ("code", "name")
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), HTTPStatus.BAD_REQUEST
    with get_session() as db:
        c = CourseService(db).create(
            code=data["code"],
            name=data["name"],
            credits=int(data.get("credits", 3)),
            description=data.get("description"),
            max_students=data.get("max_students"),
            teacher_id=data.get("teacher_id"),
        )
        db.commit()
        return ok(course_dict(c, detail=True), HTTPStatus.CREATED)


@courses_bp.route("/<int:course_id>", methods=["PATCH"])
def update_course(course_id: int):
    data = request.get_json(force=True)
    with get_session() as db:
        c = CourseService(db).update(course_id, **data)
        db.commit()
        return ok(course_dict(c, detail=True))


@courses_bp.route("/<int:course_id>", methods=["DELETE"])
def delete_course(course_id: int):
    with get_session() as db:
        CourseService(db).delete(course_id)
        db.commit()
        return ok({"message": f"Course {course_id} deleted"})


@courses_bp.route("/<int:course_id>/grades", methods=["GET"])
def course_grades(course_id: int):
    with get_session() as db:
        grades = GradeService(db).get_for_course(course_id)
        avg = GradeService(db).average_for_course(course_id)
        return ok({"data": [grade_dict(g) for g in grades], "average": avg})


@courses_bp.route("/<int:course_id>/lessons", methods=["GET"])
def course_lessons(course_id: int):
    with get_session() as db:
        lessons = LessonService(db).get_by_course(course_id)
        return ok({"data": [lesson_dict(l) for l in lessons]})


@courses_bp.route("/<int:course_id>/lessons", methods=["POST"])
def add_lesson(course_id: int):
    data = request.get_json(force=True)
    if not data.get("topic") or not data.get("start_time"):
        return jsonify({"error": "topic and start_time required"}), HTTPStatus.BAD_REQUEST
    with get_session() as db:
        lesson = LessonService(db).create(
            course_id=course_id,
            topic=data["topic"],
            start_time=datetime.fromisoformat(data["start_time"]),
            end_time=datetime.fromisoformat(data["end_time"]) if data.get("end_time") else None,
            room=data.get("room"),
            lesson_type=data.get("lesson_type", "lecture"),
        )
        db.commit()
        return ok(lesson_dict(lesson), HTTPStatus.CREATED)


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------

grades_bp = Blueprint("grades", __name__, url_prefix="/api/grades")


@grades_bp.route("/", methods=["POST"])
def assign_grade():
    data = request.get_json(force=True)
    required = ("student_id", "course_id", "value")
    missing = [f for f in required if data.get(f) is None]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), HTTPStatus.BAD_REQUEST
    with get_session() as db:
        g = GradeService(db).assign(
            student_id=int(data["student_id"]),
            course_id=int(data["course_id"]),
            value=float(data["value"]),
            grade_type=data.get("grade_type", "final"),
            notes=data.get("notes"),
        )
        db.commit()
        return ok(grade_dict(g), HTTPStatus.CREATED)


@grades_bp.route("/bulk", methods=["POST"])
def bulk_assign():
    data = request.get_json(force=True)
    if not isinstance(data, list) or not data:
        return jsonify({"error": "Expected a non-empty JSON array"}), HTTPStatus.BAD_REQUEST
    with get_session() as db:
        grades = GradeService(db).bulk_assign(data)
        db.commit()
        return ok({"created": [grade_dict(g) for g in grades]}, HTTPStatus.CREATED)


@grades_bp.route("/<int:grade_id>", methods=["PATCH"])
def update_grade(grade_id: int):
    data = request.get_json(force=True)
    if "value" not in data:
        return jsonify({"error": "value required"}), HTTPStatus.BAD_REQUEST
    with get_session() as db:
        g = GradeService(db).update_value(grade_id, float(data["value"]))
        db.commit()
        return ok(grade_dict(g))


@grades_bp.route("/<int:grade_id>", methods=["DELETE"])
def delete_grade(grade_id: int):
    with get_session() as db:
        GradeService(db).delete(grade_id)
        db.commit()
        return ok({"message": f"Grade {grade_id} deleted"})


# ---------------------------------------------------------------------------
# Cache management
# ---------------------------------------------------------------------------

cache_bp = Blueprint("cache", __name__, url_prefix="/api/cache")


@cache_bp.route("/stats", methods=["GET"])
def cache_stats():
    return ok({
        "courses": courses_cache.stats,
        "grades": grades_cache.stats,
        "students": students_cache.stats,
    })


@cache_bp.route("/clear", methods=["POST"])
def clear_cache():
    target = request.args.get("target", "all")
    cleared = []
    if target in ("all", "courses"):
        courses_cache.clear()
        cleared.append("courses")
    if target in ("all", "grades"):
        grades_cache.clear()
        cleared.append("grades")
    if target in ("all", "students"):
        students_cache.clear()
        cleared.append("students")
    return ok({"cleared": cleared})


# ---------------------------------------------------------------------------
# Transactions demo
# ---------------------------------------------------------------------------

transactions_bp = Blueprint("transactions", __name__, url_prefix="/api/transactions")


@transactions_bp.route("/enroll", methods=["POST"])
def enroll():
    data = request.get_json(force=True)
    with get_session() as db:
        result = TransactionService(db).enroll_student_with_initial_grade(
            student_id=int(data["student_id"]),
            course_id=int(data["course_id"]),
            initial_value=float(data.get("initial_value", 0.0)),
        )
        db.commit()
        return ok({
            "student": student_dict(result["student"]),
            "course": course_dict(result["course"]),
            "grade": grade_dict(result["grade"]),
        }, HTTPStatus.CREATED)


@transactions_bp.route("/transfer", methods=["POST"])
def transfer():
    data = request.get_json(force=True)
    with get_session() as db:
        result = TransactionService(db).transfer_student_course(
            student_id=int(data["student_id"]),
            from_course_id=int(data["from_course_id"]),
            to_course_id=int(data["to_course_id"]),
        )
        db.commit()
        return ok({
            "new_grade": grade_dict(result["new_grade"]),
        })
