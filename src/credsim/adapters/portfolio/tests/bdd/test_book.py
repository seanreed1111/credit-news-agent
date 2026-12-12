import pytest
from pytest_bdd import scenarios

from credsim.adapters.portfolio.tests.bdd.steps.book_steps import *
from credsim.domain.tests.bdd.steps.rules_steps import *
from credsim.tests.bdd.steps.common_steps import *

pytestmark = pytest.mark.bdd

scenarios("features/book.feature")
