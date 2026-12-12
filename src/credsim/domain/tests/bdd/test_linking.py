import pytest
from pytest_bdd import scenarios

from credsim.domain.tests.bdd.steps.linking_steps import *
from credsim.tests.bdd.steps.common_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/linking.feature")
