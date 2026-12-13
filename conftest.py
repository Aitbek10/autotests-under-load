import pytest

_summaries: list[tuple[str, str]] = []


@pytest.fixture(scope="session")
def load_summary():
    """Через эту функцию тесты сохраняют итоги нагрузки — они печатаются в конце запуска."""

    def add(title: str, text: str):
        _summaries.append((title, text))

    return add


def pytest_terminal_summary(terminalreporter):
    for title, text in _summaries:
        terminalreporter.section(title)
        terminalreporter.write_line(text)
