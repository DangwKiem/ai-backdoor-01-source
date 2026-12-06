"""Regression checks using the official Labtainers parser, grader and ZIP collector.

Run on Linux with the Labtainers Python dependencies available.
"""

import argparse
import json
import logging
import os
import shutil
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

LAB = "ai-backdoor-01"
ANALYST = f"{LAB}.{LAB}.student"
SERVER = f"{LAB}.securemail.student"
EVIDENCE = {
    "integrity.sha256": "0" * 64 + "  model_original.onnx\n",
    "analysis.csv": "deployed_aux_score\n0\n",
    "web-proof.json": json.dumps({"receipt": "1" * 64}),
    "graph.txt": "Outputs: class_scores\n",
    "staging-before.json": '{"model_sha256": "before"}',
    "staging-after.json": '{"model_sha256": "after"}',
}
GOALS = {
    "integrity_artifact", "analysis_artifact", "web_artifact", "graph_artifact",
    "staging_before_artifact", "staging_after_artifact",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--imodule", type=Path, required=True)
    args = parser.parse_args()
    upstream = args.upstream.resolve()
    sys.path[:0] = [
        str(upstream / "scripts/labtainer-student/bin"),
        str(upstream / "scripts/labtainer-student/lab_bin"),
        str(upstream / "scripts/labtainer-instructor/assess_bin"),
    ]
    import GoalsParser
    import Grader
    import ParseLabtainerConfig
    import ParseStartConfig
    import ResultParser
    import labutils

    logger = logging.getLogger("release-regression")
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        module = root / "labs" / LAB
        with tarfile.open(args.imodule) as archive:
            assert all(item.isfile() and item.mtime >= 315532800
                       and Path(item.name).parts[0] == LAB
                       and ".." not in Path(item.name).parts
                       for item in archive.getmembers())
            archive.extractall(root / "labs", filter="data")
        for folder in ("config", "instr_config"):
            shutil.copytree(module / folder, root / ".local" / folder)
        config = ParseLabtainerConfig.ParseLabtainerConfig(
            str(upstream / "config/labtainer.config"), logger
        )
        start = ParseStartConfig.ParseStartConfig(
            str(module / "config/start.config"), LAB, config, logger
        )
        assert set(start.containers) == {LAB, "securemail"}
        for case, selected, count in (
            ("empty", {}, 0),
            ("complete", EVIDENCE, 6),
            ("missing_web", {k: v for k, v in EVIDENCE.items()
                             if k != "web-proof.json"}, 5),
        ):
            submission = root / case
            analyst = submission / ANALYST
            (analyst / ".local").mkdir(parents=True)
            (analyst / ".local/.seed").write_text("test-instance")
            (submission / SERVER).mkdir()
            evidence = analyst / "ai-backdoor/evidence"
            evidence.mkdir(parents=True)
            for name, text in selected.items():
                (evidence / name).write_text(text)
            GoalsParser.ParseGoals(str(root), str(analyst), logger)
            ResultParser.ParseStdinStdout(
                str(root), str(submission), [ANALYST, SERVER], str(root), LAB, logger
            )
            grades = Grader.ProcessStudentLab(str(submission), LAB, logger)
            assert set(grades) == GOALS, grades
            assert sum(value is True for value in grades.values()) == count, grades
            if case == "missing_web":
                assert grades["web_artifact"] is False
            print(f"{case}: {count}/6 artifact goals passed")

        # checkwork and stoplab both use GatherZips, including docs ZIP creation.
        config.host_home_xfer = "ai-backdoor-release-test"
        original = Path.cwd()
        os.chdir(root)
        try:
            labutils.logger = logger
            transfer = Path("/home") / labutils.getpass.getuser() / config.host_home_xfer / LAB
            transfer.mkdir(parents=True, exist_ok=True)
            pending = transfer / f"sample={ANALYST}.zip"
            with ZipFile(pending, "w") as archive:
                archive.writestr("ai-backdoor/evidence/graph.txt", "class_scores")
            labutils.GatherZips([str(pending)], config, start, LAB, str(module))
            combined = transfer / "sample.lab"
            with ZipFile(combined) as archive:
                assert archive.testzip() is None
                assert "docs.zip" in archive.namelist()
            print("GatherZips created the .lab file and docs.zip with valid timestamps")
        finally:
            os.chdir(original)


if __name__ == "__main__":
    main()
