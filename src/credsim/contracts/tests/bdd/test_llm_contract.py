import pytest
from pytest_bdd import scenarios

from credsim.contracts.tests.bdd.steps.contracts_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/llm_contract.feature")
