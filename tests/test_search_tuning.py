import os
from pathlib import Path
import re
import subprocess
import unittest

from skaks_opt.params import DEFAULT_PARAMS
from skaks_opt.spsa import SPSAState
from skaks_opt.optimize_search import search_param_space


class SearchTuningTests(unittest.TestCase):
    def test_seeded_directions_explore_even_dimensional_space(self):
        def directions():
            state = SPSAState(rng_seed=42)
            return [state.propose([0.0] * 4)[2] for _ in range(16)]

        samples = directions()
        self.assertEqual(samples, directions())
        self.assertGreater(len({tuple(d) for d in samples}), 2)
        for column in zip(*samples):
            self.assertEqual(set(column), {-1.0, 1.0})

    def test_nnue_center_is_inside_active_scalar_space(self):
        for spec in search_param_space():
            section, name = spec.name.split(".", 1)
            self.assertEqual(section, "search_nnue")
            self.assertNotIn("[", name)
            value = DEFAULT_PARAMS[section][name]
            self.assertLessEqual(spec.low, value)
            self.assertGreaterEqual(spec.high, value)

    def test_defaults_match_release(self):
        root = Path(__file__).resolve().parents[1]
        exe = Path(
            os.environ.get("SKAKS_TEST_ENGINE", root / "build/release/src/skaks")
        )
        if not exe.is_file():
            self.skipTest("Build Skaks or set SKAKS_TEST_ENGINE")
        output = subprocess.run(
            [exe, "--uci", "--no-polyglot"],
            input="uci\nquit\n",
            text=True,
            capture_output=True,
            check=True,
            env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
            timeout=15,
        ).stdout
        options = dict(re.findall(r"option name (\w+) type \w+ default (\S+)", output))
        for spec in search_param_space():
            name = spec.name.split(".", 1)[1]
            self.assertEqual(
                float(options[name]), DEFAULT_PARAMS["search_nnue"][name], name
            )
