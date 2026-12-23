"""Offline checks for session ownership and schematic lifetime."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch
from typhoon_lab.runtime import cleanup, execute_case, execute_smoke, inspect_model, no_active_simulation
from typhoon_lab.utils import PROJECT


class StartupGuardTests(unittest.TestCase):
    def test_unloaded_session_does_not_query_running_state(self):
        hil = Mock()
        hil.get_model_file_path.return_value = None
        hil.is_simulation_running.side_effect = AssertionError(
            "running-state query would emit Model was not loaded"
        )
        no_active_simulation(hil)
        hil.is_simulation_running.assert_not_called()

    def test_loaded_running_session_is_preserved(self):
        hil = Mock()
        hil.get_model_file_path.return_value = "existing.cpd"
        hil.is_simulation_running.return_value = True
        with self.assertRaisesRegex(RuntimeError, "already has a running simulation"):
            no_active_simulation(hil)
        hil.stop_simulation.assert_not_called()
        hil.load_model.assert_not_called()

    def test_loaded_stopped_session_can_proceed(self):
        hil = Mock()
        hil.get_model_file_path.return_value = "existing.cpd"
        hil.is_simulation_running.return_value = False
        no_active_simulation(hil)
        hil.is_simulation_running.assert_called_once_with()

    def test_failed_path_query_is_not_treated_as_unloaded(self):
        for value in (False, ""):
            with self.subTest(value=value):
                hil = Mock()
                hil.get_model_file_path.return_value = value
                with self.assertRaisesRegex(RuntimeError, "loaded model"):
                    no_active_simulation(hil)
                hil.is_simulation_running.assert_not_called()

    def test_path_query_exception_is_not_suppressed(self):
        hil = Mock()
        hil.get_model_file_path.side_effect = OSError("API unavailable")
        with self.assertRaisesRegex(OSError, "API unavailable"):
            no_active_simulation(hil)
        hil.is_simulation_running.assert_not_called()


class SessionCleanupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cpd = str(self.root / "model Target files" / "model.cpd")
        self.api, self.hil = Mock(), Mock()
        self.api.load.return_value = self.api.compile.return_value = True
        self.api.get_compiled_model_file.return_value = self.cpd
        self.hil.get_model_file_path.return_value = None
        self.hil.load_model.return_value = self.hil.start_simulation.return_value = True
        self.hil.stop_simulation.return_value = self.hil.set_scada_input_value.return_value = True
        self.hil.get_sim_time.return_value = 0
        self.hil.read_analog_signal.side_effect = [-10, 0, 10]
        for name, value in (("api_modules", (self.api, self.hil)), ("environment", {}),
                            ("snapshot_code", {}), ("source_copy", (self.root / "model.tse", {})),
                            ("wait_sim", .001)):
            p = patch("typhoon_lab.runtime." + name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def test_smoke_closes_before_device_load_without_recovery(self):
        def load(**kwargs):
            self.api.close_model.assert_called_once_with()
            return True
        self.hil.load_model.side_effect = load
        result = execute_smoke(self.root)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["cleanup_issues"], [])
        self.assertNotIn("session_recovery", result)
        self.hil.is_simulation_running.assert_not_called()

    def test_inspection_closes_even_if_reading_fails(self):
        with patch("typhoon_lab.adapters.get_adapter") as adapter:
            adapter.return_value.source_model_id = "rlc_filter"
            adapter.return_value.inspect_parameters.side_effect = ValueError("read failed")
            self.api.close_model.side_effect = OSError("close failed")
            with self.assertLogs("typhoon_lab.runtime"), self.assertRaisesRegex(ValueError, "read failed"):
                inspect_model()
        self.api.close_model.assert_called_once_with()

    def test_compile_and_close_failures_both_survive(self):
        self.api.compile.return_value = False
        self.api.close_model.side_effect = OSError("close failed")
        result = execute_smoke(self.root)
        self.assertIn("compile loopback", result["error"])
        self.assertEqual(result["cleanup_issues"], ["close_model: close failed"])
        self.hil.load_model.assert_not_called()

    def test_unloaded_schematic_is_not_closed(self):
        self.api.load.return_value = False
        self.assertEqual(execute_smoke(self.root)["status"], "error")
        self.api.close_model.assert_not_called()

    def test_mock_without_close_method_is_supported(self):
        del self.api.close_model
        self.assertEqual(execute_smoke(self.root)["status"], "passed")

    def test_capture_failure_reloads_only_owned_model_and_preserves_error(self):
        from typhoon_lab.adapters.boost import BoostAdapter
        config = json.loads((PROJECT / "configs/boost_reference_step.json").read_text(encoding="utf-8"))
        config["events"] = []
        self.api.save_as.return_value = True
        h = self.hil
        h.get_sources.return_value = [["Vin"]]
        h.get_analog_signals.return_value = [list(BoostAdapter.signals)]
        h.get_sim_step.return_value = .5e-6
        h.start_capture.return_value = True
        h.capture_in_progress.return_value = h.timeout_occurred.return_value = False
        h.stop_simulation.return_value = False
        h.get_model_file_path.side_effect = [None, self.cpd]
        h.is_simulation_running.side_effect = [True, True, False]
        with patch.object(BoostAdapter, "prepare", return_value={}), patch.object(
                BoostAdapter, "initialize", return_value={}), patch("typhoon_lab.reporting.write_report"):
            execute_case(self.root, config)
        result = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))
        self.api.close_model.assert_called_once_with()
        h.start_simulation.assert_called_once_with()
        self.assertEqual(h.load_model.call_args_list, [call(file=self.cpd, vhil_device=True)] * 2)
        self.assertEqual(result["status"], "error")
        self.assertIn("timeout_occurred=False, buffer_len=0, running=True", result["error"])
        self.assertIn("stop_simulation", result["cleanup_issues"][0])
        self.assertEqual(result["session_recovery"],
                         dict(loaded_model=self.cpd, reload_result=True, running_after=False))
        log = (self.root / "run.log").read_text(encoding="utf-8")
        self.assertIn(json.dumps(result["session_recovery"], ensure_ascii=False), log)

    def test_failed_stop_does_not_reload_external_or_uncertain_session(self):
        for loaded, running in [(str(self.root.parent / "model.cpd"), True), (None, True),
                                ("model.cpd", True), (self.cpd, False), (self.cpd, 1)]:
            with self.subTest(loaded=loaded, running=running):
                self.hil.stop_simulation.return_value = False
                self.hil.is_simulation_running.return_value = running
                self.hil.get_model_file_path.return_value = loaded
                manifest = {}
                cleanup(self.hil, True, False, self.root, cpd=self.cpd, manifest=manifest)
                self.assertNotIn("session_recovery", manifest)
                self.hil.load_model.assert_not_called()

    def test_no_start_or_missing_cpd_never_probes_session(self):
        self.hil.stop_simulation.return_value = False
        cleanup(self.hil, False, False, self.root, cpd=self.cpd, manifest={})
        self.hil.stop_simulation.assert_not_called()
        cleanup(self.hil, True, False, self.root, cpd="", manifest={})
        self.hil.is_simulation_running.assert_not_called()
        self.hil.load_model.assert_not_called()

    def test_reload_exception_keeps_stop_error_and_records_running_state(self):
        self.hil.stop_simulation.side_effect = OSError("stop failed")
        self.hil.is_simulation_running.return_value = True
        self.hil.get_model_file_path.side_effect = [None, self.cpd]
        self.hil.load_model.side_effect = [True, OSError("reload failed")]
        result = execute_smoke(self.root)
        self.assertEqual(result["status"], "error")
        self.assertIn("stop failed", result["cleanup_issues"][0])
        self.assertEqual(result["session_recovery"]["reload_error"], "reload failed")
        self.assertIsNone(result["session_recovery"]["reload_result"])
        self.assertIs(result["session_recovery"]["running_after"], True)
        self.hil.start_simulation.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
