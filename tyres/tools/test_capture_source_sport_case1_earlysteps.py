"""Narrow phase and integrity test for the bounded source Case-1 capture."""
from __future__ import annotations

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.capture_source_sport_case1_earlysteps import capture, validate


def main() -> None:
    with TemporaryDirectory() as temp:
        out = Path(temp) / "case1-first2"
        report = capture(out, points=(1, 2))
        if validate(out) != report:
            raise AssertionError("Early source capture report readback")
        transition = report["source_provenance"]["display_transition"]
        if (report["source_provenance"]["display_start"] != 22 or
                transition["source_case0_checkpoint"] != 19 or
                transition["native_case0_success"] != 20 or
                transition["native_case1_entry"] != 22):
            raise AssertionError("Matched 20,000-step display transition was not carried")
        if [(r["completed_steps"], r["phase"]) for r in report["rows"]] != [
                (1, "exit"), (1, "scheduled_model"),
                (2, "exit"), (2, "scheduled_model")]:
            raise AssertionError("Early source phase ordering")
        for i in (0, 2):
            exit_row, scheduled = report["rows"][i:i + 2]
            if (exit_row["global_scheduler_counter"] + 1 !=
                    scheduled["global_scheduler_counter"] or
                    exit_row["vectors_sha256"] != scheduled["vectors_sha256"] or
                    exit_row["contact_sha256"] != scheduled["contact_sha256"] or
                    exit_row["active_previous_force_sha256"] !=
                    scheduled["active_previous_force_sha256"]):
                raise AssertionError("Modeled adaptive phase changed non-control state")
        if abs(report["rows"][0]["combined_error_n"] - 182.0808957551621) > 1e-10:
            raise AssertionError("First source Case-1 force error drifted")
        file = out / "step001-exit.contact.f64le"
        damaged = bytearray(file.read_bytes())
        damaged[0] ^= 1
        file.write_bytes(damaged)
        try:
            validate(out)
        except ValueError as error:
            if "digest" not in str(error):
                raise
        else:
            raise AssertionError("Damaged contact vector accepted")
    print("Case-1 source early phases and file integrity verified")


if __name__ == "__main__":
    main()
