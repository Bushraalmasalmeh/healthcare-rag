from healthcare_rag import config


def test_paths_exist():
    assert config.DATA_RAW_DIR.is_dir()
    assert config.DATA_PROCESSED_DIR.is_dir()
    assert config.VECTORSTORE_DIR.is_dir()


def test_project_root_is_correct():
    assert (config.BASE_DIR / "pyproject.toml").is_file()
