"""Offline regressions; no VM or network traffic required."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.engine.sim import SimEngine
from app.judge_recording import load_judge_recording
from app.protocol import PolicyForecast


class DemoRegressionTests(unittest.TestCase):
    def test_passive_ignores_forecast_but_keeps_thermal_interlock(self):
        engine = SimEngine()
        engine.apply_command("set_auto_pilot", {"enabled": True, "predictive_mode": False})
        engine.reset()
        self.assertFalse(engine.policies.predictive_mode)
        engine.attack.active = True
        engine.attack.intensity_gbps = 9
        engine._last_forecast = engine._compute_twin_forecast()
        engine._last_forecast.recommended = "scrub"
        with patch.object(engine, "_detect_anomalies", return_value={"ddos_detected": True, "scan_detected": False, "link_los_detected": False}):
            engine._run_auto_pilot(.4)
            self.assertFalse(engine.policies.scrub)
            self.assertIsNotNone(engine.policies.meter_rate_gbps)
            engine._rack_temp_out["A2"] = engine.policies.thermal_threshold_c
            engine._run_auto_pilot(.1)
            self.assertTrue(engine.policies.scrub)

    def test_5g_has_no_override(self):
        engine = SimEngine()
        engine.attack.active = True
        engine.attack.intensity_gbps = 5
        def rollout(strategy, _):
            return PolicyForecast(strategy=strategy, pred_loss_pct=0, pred_a2_peak_c=35,
                pred_a2_steady_c=34, pred_b3_steady_c=31, pred_pue=1.2,
                breaches_redline=strategy == "meter")
        with patch.object(engine, "_rollout_policy", side_effect=rollout):
            self.assertEqual(engine._compute_twin_forecast().recommended, "scrub")

    def test_legacy_times_and_missing_b3_evidence_are_not_verified(self):
        path = Path(__file__).resolve().parents[1] / "judge-recording.json"
        raw = json.loads(path.read_text())
        raw.pop("timing_schema", None)
        raw["scenes"][2]["steps"][4]["network"].pop("border_policer_drop_pps", None)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "recording.json"
            p.write_text(json.dumps(raw))
            legacy = load_judge_recording(p)
            self.assertIsNone(legacy[15].frame["stage"]["ms"])
            self.assertFalse(legacy[15].frame["stage"]["passed"])
            raw["timing_schema"] = "measured-v1"
            for scene in raw["scenes"]:
                for row in scene["steps"]:
                    row["timing_basis"] = "local"
                    row["ms"] = 1
            p.write_text(json.dumps(raw))
            current = load_judge_recording(p)
            self.assertEqual(current[15].frame["stage"]["ms"], 1)
            self.assertEqual(current[15].frame["stage"]["total_ms"], 5)


if __name__ == "__main__":
    unittest.main()
