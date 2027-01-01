import numpy as np
import pytest

from forge.score.image import _ciede2000, delta_e2000, psnr, ssim


def test_identical_images_are_perfect():
    img = np.random.default_rng(0).random((16, 16, 3))
    assert psnr(img, img) == float("inf")
    assert ssim(img, img) == pytest.approx(1.0)
    assert delta_e2000(img, img) == pytest.approx(0.0, abs=1e-9)


def test_psnr_known_value():
    ref = np.zeros((8, 8, 3))
    cand = np.full((8, 8, 3), 0.1)  # MSE = 0.01 -> 20 dB
    assert psnr(cand, ref) == pytest.approx(20.0)


def test_ssim_drops_with_noise():
    rng = np.random.default_rng(1)
    ref = np.full((32, 32, 3), 0.5)
    low = ref + rng.normal(0, 0.01, ref.shape)
    high = ref + rng.normal(0, 0.1, ref.shape)
    assert ssim(high, ref) < ssim(low, ref) < 1.0


# Pairs from Sharma, Wu & Dalal (2005), the standard CIEDE2000 test data.
@pytest.mark.parametrize("lab1, lab2, expected", [
    ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
    ((50, 3.1571, -77.2803), (50, 0, -82.7485), 2.8615),
    ((50, 2.8361, -74.0200), (50, 0, -82.7485), 3.4412),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((50, 2.5, 0), (73, 25, -18), 27.1492),
])
def test_ciede2000_matches_published_pairs(lab1, lab2, expected):
    got = _ciede2000(np.array(lab1, float), np.array(lab2, float))
    assert got == pytest.approx(expected, abs=1e-4)


def test_rejects_bad_input():
    a = np.zeros((4, 4, 3))
    with pytest.raises(ValueError):
        psnr(a, np.zeros((4, 5, 3)))
    bad = a.copy()
    bad[0, 0, 0] = np.nan
    with pytest.raises(ValueError):
        psnr(bad, a)
