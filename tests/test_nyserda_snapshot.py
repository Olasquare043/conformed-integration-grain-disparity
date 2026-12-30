"""The NYSERDA cutoff snapshot keeps every value and rejects a changed export layout."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from cigd.config import load_config
from cigd.ingest.nyserda import read_price_panel, snapshot_path, write_cutoff_snapshot

PLAIN_EXPORT = "Date,Value\n01/15/2024,3.10\n01/08/2024,3.05\n01/01/2024,\n"
QUOTED_EXPORT = '"Date","Value"\n"01/15/2024","3.10"\n"01/08/2024","3.05"\n"01/01/2024",""\n'


@pytest.mark.parametrize("text", [PLAIN_EXPORT, QUOTED_EXPORT])
@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_snapshot_is_the_same_for_every_export_layout(
    tmp_path: Path, text: str, line_ending: str, encoding: str
) -> None:
    export = tmp_path / "export.csv"
    export.write_bytes(text.replace("\n", line_ending).encode(encoding))
    snapshot = tmp_path / "snapshot.csv"

    write_cutoff_snapshot(export, snapshot, cutoff=date(2024, 1, 8))

    assert snapshot.read_bytes() == b"Date,Value\n01/08/2024,3.05\n01/01/2024,\n"


def test_changed_export_columns_stop_the_run(tmp_path: Path) -> None:
    config = replace(load_config("smoke"), data_root=tmp_path)
    frozen = snapshot_path(config)
    frozen.parent.mkdir(parents=True)
    frozen.write_text("Date,Some Renamed Column\n01/01/2024,3.00\n", encoding="utf-8")

    with pytest.raises(ValueError, match="columns changed"):
        read_price_panel(config)
