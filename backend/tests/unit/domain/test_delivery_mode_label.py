"""US-ENT-01 T1: one name per delivery mode for every channel."""

import pytest

from domain.order import DeliveryMode


@pytest.mark.parametrize(
    ("mode", "label"),
    [
        (DeliveryMode.DELIVERY, "Envío a domicilio"),
        (DeliveryMode.PICKUP, "Retiro en el local"),
    ],
)
def test_each_mode_has_its_label(mode, label):
    assert mode.label == label


def test_every_mode_has_a_label():
    assert all(mode.label for mode in DeliveryMode)


def test_label_from_the_stored_value():
    assert DeliveryMode("pickup").label == "Retiro en el local"
