import pytest
from pytest_bdd import scenarios

from credsim.adapters.analysts.tests.bdd.steps.analyst_steps import *
from credsim.adapters.news.tests.bdd.steps.generator_steps import *
from credsim.tests.bdd.steps.common_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/langgraph_analyst.feature", "features/keyword_baseline.feature")
