
import subprocess
import sys
import os
import time
import webbrowser

project_folder = os.path.dirname(os.path.abspath(__file__))
app_file = os.path.join(project_folder, "app.py")

process = subprocess.Popen(
    [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        app_file,
        "--server.headless=true"
    ],
    cwd=project_folder
)

time.sleep(4)
webbrowser.open("http://localhost:8501")

process.wait()
