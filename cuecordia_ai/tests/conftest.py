import pytest

from cuecordia_ai.world import load_config, load_locations


@pytest.fixture(scope='session')
def locs():
    return load_locations()


@pytest.fixture(scope='session')
def cfg():
    return load_config()
