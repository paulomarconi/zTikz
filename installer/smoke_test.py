"""Check that a built zTikz.exe works without Python, conda or anything else on PATH.

    python installer/smoke_test.py path/to/zTikz.exe

Opens a drawing with the program (windowless, with throwaway data and temp folders) and waits
for the compiled PDF. Needs pdflatex installed in one of its usual folders.
"""
import glob
import os
import subprocess
import sys
import tempfile
import time

TIMEOUT_S = 120
DRAWING = "\\begin{tikzpicture}\n\\draw (0,0) -- (1.2345,1);\n\\end{tikzpicture}\n"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def main(exe):
    with tempfile.TemporaryDirectory(prefix="smoke-", ignore_cleanup_errors=True) as tmp:
        drawing = os.path.join(tmp, "dibujo \u00e1.tex")          # a space and an accent on purpose
        with open(drawing, "w", encoding="utf-8") as f:
            f.write(DRAWING)
        root = os.environ["SystemRoot"]
        env = dict(os.environ, PATH=rf"{root}\System32;{root}", TEMP=tmp, TMP=tmp,
                   ZTIKZ_DATA_DIR=os.path.join(tmp, "data"), QT_QPA_PLATFORM="offscreen")
        process = subprocess.Popen([os.path.abspath(exe), drawing], env=env, cwd=tmp)
        try:
            deadline = time.monotonic() + TIMEOUT_S
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    return f"the program exited early with code {process.returncode}"
                for tex in glob.glob(os.path.join(tmp, "ztikz-*", "temp.tex")):
                    if "1.2345" in read(tex) and os.path.exists(tex[:-4] + ".pdf"):
                        return None
                time.sleep(0.1)
            return f"no PDF of the opened file after {TIMEOUT_S} s"
        finally:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
            process.wait()


if __name__ == "__main__":
    problem = main(sys.argv[1])
    print("Smoke test " + (f"FAILED: {problem}" if problem else "passed"))
    sys.exit(1 if problem else 0)
