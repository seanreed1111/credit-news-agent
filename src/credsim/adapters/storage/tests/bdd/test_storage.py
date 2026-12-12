import pytest
from pytest_bdd import scenarios

from credsim.adapters.storage.tests.bdd.steps.storage_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/storage.feature")
