"""Test runner script for Phase 1 verification tests.
Runs test_canonical_entities and test_api_analytics with full reporting and clean exit.
"""

import os
import sys
import unittest

# Ensure environment
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

loader = unittest.TestLoader()
suite = unittest.TestSuite()

# Add test modules
import tests.test_canonical_entities as t_canon
suite.addTests(loader.loadTestsFromModule(t_canon))

import tests.test_api_analytics as t_analytics
suite.addTests(loader.loadTestsFromModule(t_analytics))

runner = unittest.TextTestRunner(verbosity=2, stream=sys.stdout)
res = runner.run(suite)
sys.exit(0 if res.wasSuccessful() else 1)
