#!/usr/bin/env python3
"""
University Management System — Entry Point

Usage:
    python main.py          → Interactive console UI
    python main.py api      → Start Flask REST API server
    python main.py seed     → Seed DB with demo data only
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_console():
    from console import main_menu
    main_menu()


def run_api():
    from app.models import Base, engine, SessionLocal
    from app.api import create_app
    from app.seed import seed

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed(db)

    app = create_app()
    print("Starting University API on http://127.0.0.1:5000")
    print("Press Ctrl+C to stop.\n")
    app.run(debug=False, host="127.0.0.1", port=5000)


def run_seed():
    from app.models import Base, engine, SessionLocal
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        from app.seed import seed
        seed(db)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "console"
    if mode == "api":
        run_api()
    elif mode == "seed":
        run_seed()
    else:
        run_console()
