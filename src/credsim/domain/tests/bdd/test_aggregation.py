import pytest
from pytest_bdd import scenarios

from credsim.domain.tests.bdd.steps.aggregation_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/aggregation.feature")
