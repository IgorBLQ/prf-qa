import os

from hypothesis import HealthCheck, settings

# Building and validating frames takes longer than hypothesis' default 200 ms deadline on a busy
# CI runner, so the deadline is off. mutmut runs each test class from more than one instance,
# which hypothesis would report as "differing executors"; the tests keep no state on the
# instance, so that check is off too. "thorough" runs many more examples:
#   HYPOTHESIS_PROFILE=thorough uv run pytest tests/test_clean_properties.py
COMMON = settings(deadline=None, suppress_health_check=[HealthCheck.differing_executors])
settings.register_profile("default", COMMON)
settings.register_profile("thorough", COMMON, max_examples=2000)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))
