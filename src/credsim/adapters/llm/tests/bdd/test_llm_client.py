import pytest
from pytest_bdd import scenarios

from credsim.adapters.llm.tests.bdd.steps.llm_client_steps import *
from credsim.contracts.tests.bdd.steps.contracts_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/llm_client_adapter.feature")
