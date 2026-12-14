"""The rules still find the planted issues. Run with the venv that has semgrep."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def test_rules_find_planted_issues():
    fixtures = ROOT / "demo" / "scanner_fixtures"
    out = subprocess.run([sys.executable, str(ROOT / "scanner" / "scan.py"), "."], cwd=fixtures,
                         capture_output=True, encoding="utf-8", check=True).stdout
    got = {(f["file"], f["line"]) for f in json.loads(out)["findings"]}
    want = {("vuln.py", n) for n in (9, 15, 20, 25)} | {("vuln.c", n) for n in (7, 13, 14, 18)}
    want |= {("vuln.cu", 13), ("vuln.cu", 14)}
    assert want <= got, sorted(want - got)
    assert ("vuln.cu", 16) not in got  # a checked cudaMemcpy is not an issue


def test_repaired_cuda_rescans_clean(tmp_path):
    # Re-scan is the only check available without nvcc, so it must accept a correct repair.
    source = (ROOT / "demo" / "original" / "vector_add.cu").read_text(encoding="utf-8")
    fixed = source.replace("i <= n", "i < n")
    for call in ("cudaMalloc(&dev, n * sizeof(float));",
                 "cudaMemcpy(dev, host, n * sizeof(float), cudaMemcpyHostToDevice);"):
        fixed = fixed.replace(f"    {call}", f"    if ({call[:-1]} != cudaSuccess) return 1;")
    for name, text, expected in (("broken.cu", source, 2), ("fixed.cu", fixed, 0)):
        (tmp_path / name).write_text(text, encoding="utf-8")
        out = subprocess.run([sys.executable, str(ROOT / "scanner" / "scan.py"), name], cwd=tmp_path,
                             capture_output=True, encoding="utf-8", check=True).stdout
        assert len(json.loads(out)["findings"]) == expected, out
