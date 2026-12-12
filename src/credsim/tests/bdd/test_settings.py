import pytest
from pytest_bdd import scenarios

from credsim.tests.bdd.steps.settings_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/settings.feature")
