"""scripts/train/stable_ids_releases.py on two small invented builds: the comparison that the Kaggle kernel runs on two Overture releases."""
import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stable_ids_releases", ROOT / "scripts/train/stable_ids_releases.py")
sr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sr)


def write(path, rows):
    pd.DataFrame(rows, columns=["source", "src_id", "canonical"]).to_parquet(path, index=False)


def test_two_builds(tmp_path):
    # old build: hotels {a,b,x1}, {c}, {d,e}; new build: rows in another order (so other roots), e leaves, f joins {c}
    write(tmp_path / "old.parquet", [(0, "a", 0), (0, "b", 0), (1, "x1", 0), (0, "c", 3), (0, "d", 4), (0, "e", 4)])
    write(tmp_path / "new.parquet", [(0, "d", 0), (0, "f", 1), (0, "c", 1), (0, "b", 3), (0, "a", 3), (1, "x1", 3)])
    r = sr.main(["--old", str(tmp_path / "old.parquet"), "--new", str(tmp_path / "new.parquet"), "--labels", "r1", "r2", "--out", str(tmp_path / "m.json")])
    assert r["records"] == {"old": 6, "new": 6, "in_both": 5, "only_old": 1, "only_new": 1, "overture_in_both": 4, "osm_in_both": 1}
    s = r["schemes"]
    assert s["carried over"]["records_changed_id"] == 0 and s["carried over"]["old_ids_now_naming_another_hotel"] == 0
    assert s["union-find root (today)"]["records_changed_id"] == 5
    assert s["union-find root (today)"]["old_ids_now_naming_another_hotel"] > 0
    assert s["smallest code"]["records_changed_id"] == 0
    # {c} gained f and {d, e} lost e: c and d sit in hotels whose codes changed; a, b and x1 do not
    assert abs(r["codes_in_hotels_whose_codes_changed"] - 2 / 5) < 1e-9
    assert (tmp_path / "m.json").exists()
