#run test

from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys


def main() -> int:
    root = Path(__file__).resolve().parent
    report_path = root / "test_report.txt"

    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{root}{os.pathsep}{existing_pythonpath}"
        if existing_pythonpath
        else str(root)
    )

    cmd = [sys.executable, "-m", "pytest", "-v", "--tb=short"]
    proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True)

    timestamp = datetime.now(timezone.utc).isoformat()
    content = (
        f"Unit Test Report - {timestamp}\n"
        f"Command: {' '.join(cmd)}\n"
        f"Exit Code: {proc.returncode}\n"
        f"{'=' * 64}\n"
        f"{proc.stdout}\n"
        f"{proc.stderr}\n"
    )
    report_path.write_text(content, encoding="utf-8")

    print(proc.stdout)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr)
    print(f"Reporte generado en: {report_path}")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
