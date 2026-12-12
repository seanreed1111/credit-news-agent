import pytest
from pytest_bdd import scenarios

from credsim.adapters.news.tests.bdd.steps.generator_steps import *
from credsim.tests.bdd.steps.common_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/generator.feature")
