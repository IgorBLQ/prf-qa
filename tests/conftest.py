import os

from hypothesis import settings

# Building and validating frames takes longer than hypothesis' default 200 ms deadline on a busy
# CI runner, so the deadline is off. "thorough" runs many more examples:
#   HYPOTHESIS_PROFILE=thorough uv run pytest tests/test_clean_properties.py
settings.register_profile("default", deadline=None)
settings.register_profile("thorough", deadline=None, max_examples=2000)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))
