from __future__ import annotations

import pytest


@pytest.fixture(scope="session")
def starter_run(starter_root, tmp_path_factory):
    """One ingest of the starter collection shared by every scientific test."""
    from reviewer.ingestion.ingest import ingest_collection

    return ingest_collection(starter_root, tmp_path_factory.mktemp("starter_ingest"))
