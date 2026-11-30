"""Shared test setup. The older suites drive the original ten-question opening, so the open
story turn is off by default here; tests/test_story.py turns it on per test."""
import os

os.environ.setdefault("SAAKH_STORY", "0")
