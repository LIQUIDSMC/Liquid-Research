"""Synthetic Parquet read accounting checks."""

import io

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from mc03_synthetic_read_budget import (
    ReadBudgetExceeded,
    SyntheticBudgetStream,
    SyntheticReadBudget,
)


def test_parquet_reads_charge_shared_budget():
    buffer = io.BytesIO()
    pq.write_table(
        pa.table({"instrument_id": ["BTC", "ETH"] * 1000,
                  "trade_time": list(range(2000))}),
        buffer,
    )
    data = buffer.getvalue()
    budget = SyntheticReadBudget(100 * len(data))
    for columns in (["instrument_id"], ["instrument_id", "trade_time"]):
        with pa.PythonFile(SyntheticBudgetStream(data, budget), mode="r") as stream:
            table = pq.read_table(stream, columns=columns, use_threads=False)
            assert table.num_rows == 2000
    assert 2 * len(data) < budget.requested <= budget.limit


def test_seek_and_failed_read_do_not_refund():
    budget = SyntheticReadBudget(4)
    with SyntheticBudgetStream(b"abcdef", budget) as stream:
        assert stream.read(4) == b"abcd"
        stream.seek(0)
        with pytest.raises(ReadBudgetExceeded):
            stream.read(1)
    assert budget.requested == 4
