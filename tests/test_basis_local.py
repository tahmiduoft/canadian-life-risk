import io, zipfile
import numpy as np
import openpyxl
import pytest
from liferisk.paths import RAW
from liferisk.actuarial import mortality
from test_actuarial import backward


@pytest.mark.skipif(
    not (RAW / "experience.zip").exists() or not (RAW / "cia2014.xlsx").exists(),
    reason="requires original local CIA sources",
)
def test_two_official_workbooks_agree_and_backward_reserve():
    from liferisk.actuarial import policy

    with zipfile.ZipFile(RAW / "experience.zip") as z:
        w = openpyxl.load_workbook(
            io.BytesIO(z.read("ILMSdb.xlsm")), read_only=True, data_only=True
        )
        rows = list(w["CIA2014"].values)
    for sex, smoke, column in [
        ("M", "sm", 1),
        ("F", "sm", 24),
        ("M", "ns", 47),
        ("F", "ns", 70),
    ]:
        for age in range(20, 66):
            q = np.array(rows[age + 5][column : column + 20])
            np.testing.assert_allclose(
                mortality(age, sex, smoke, "cia"), q, atol=0, rtol=0
            )
            r, _ = policy(age, sex, smoke, 250000)
            p = r["premium"]
            assert 200 + backward(
                q, 0.04, 0.035, 250000, p, 45, 300, 0.11
            ) == pytest.approx(0, abs=2e-9)
            v, _ = policy(age, sex, smoke, 250000, "cia", 5, p)
            assert v["liability"] == pytest.approx(
                backward(q[5:], 0.04, 0.035, 250000, p, 45, 300, 0.06)
            )
