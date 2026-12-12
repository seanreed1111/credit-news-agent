import pytest
from pytest_bdd import scenarios

from credsim.tests.bdd.steps.common_steps import *
from credsim.tests.bdd.steps.run_steps import *
from credsim.tests.bdd.steps.settings_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/run.feature", "features/cli.feature")
