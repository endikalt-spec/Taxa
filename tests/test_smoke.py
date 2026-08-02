def test_package_exposes_version():
    import taxa

    assert isinstance(taxa.__version__, str)
    assert taxa.__version__
