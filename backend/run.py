import os
import sys

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VENV_PYTHON = os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe")

if os.path.exists(VENV_PYTHON):
    current_python = os.path.abspath(sys.executable)
    expected_python = os.path.abspath(VENV_PYTHON)
    if current_python.lower() != expected_python.lower():
        os.execv(expected_python, [expected_python] + sys.argv)

sys.path.insert(0, os.path.dirname(__file__))

from app.main import app
import uvicorn

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)