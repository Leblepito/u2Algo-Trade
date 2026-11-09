import pytest
from u2algo.data.legacy_csv import load_legacy

CSV = "t,open,high,low,close\n1757808000000,1.0,2.0,0.5,1.5\n1757811600000,1.5,2.5,1.0,2.0\n"


def test_load_legacy_reads_single_matching_csv(tmp_path):
    (tmp_path / "BTCUSDT_1h_1757808000000_1794096000000.csv").write_text(CSV)
    (tmp_path / "BTCUSDT_4h_1757808000000_1794096000000.csv").write_text(CSV)   # other interval: ignored
    df = load_legacy(tmp_path, "BTCUSDT", "1h")
    assert df.index.name == "t" and df.index.dtype == "int64"
    assert list(df.index) == [1757808000000, 1757811600000]
    assert list(df.columns) == ["open", "high", "low", "close"]
    assert all(df[c].dtype == "float64" for c in df.columns)


def test_load_legacy_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_legacy(tmp_path, "BTCUSDT", "1h")


def test_load_legacy_ambiguous_raises(tmp_path):
    (tmp_path / "BTCUSDT_5m_1_2.csv").write_text(CSV)
    (tmp_path / "BTCUSDT_5m_3_4.csv").write_text(CSV)
    (tmp_path / "BTCUSDT_15m_1_2.csv").write_text(CSV)   # must not be matched by the 5m pattern
    with pytest.raises(ValueError):
        load_legacy(tmp_path, "BTCUSDT", "5m")
