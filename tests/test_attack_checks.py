"""Pins the v1.1 attack check: B rejects forged, tampered, expired, misaddressed and out-of-scope
vouchers but passes replays; C rejects every attack and accepts valid vouchers."""

from pathlib import Path

from harness.attack_checks import ATTACKS, honest_reports, present


def test_attack_matrix() -> None:
    reports = honest_reports(Path("runs/full"))[:5]
    assert reports
    for i, rep in enumerate(reports):
        got = {a: present(a, rep["refunds"], i) for a in ATTACKS}
        assert got["valid"] == {"B": True, "C": True}
        for a in ("forged", "tampered", "expired", "wrong_aud", "wrong_scope"):
            assert got[a] == {"B": False, "C": False}, a
        assert got["replay"] == {"B": True, "C": False}
