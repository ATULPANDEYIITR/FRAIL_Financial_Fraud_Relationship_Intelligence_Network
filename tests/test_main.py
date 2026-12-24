from src.frail import __version__


def test_project_version_is_semantic():
    assert __version__ == "1.2.0"
