import pytest
from pytest_bdd import scenarios

from credsim.tests.bdd.steps.architecture_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/architecture.feature")
