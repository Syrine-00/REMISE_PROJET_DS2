import pytest

# Active le mode auto pour pytest-asyncio :
# tous les tests async sont reconnus sans décorateur @pytest.mark.asyncio
def pytest_configure(config):
    config.addinivalue_line(
        "markers", "asyncio: mark test as async"
    )
