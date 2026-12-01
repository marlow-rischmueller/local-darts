"""Checkout Training mit einem wählbaren festen Startwert."""

from dataclasses import replace

from .base import ConfigField, SLOTS_PER_VISIT
from .checkout_training import FINISH_170, CheckoutTrainingRules
from .x01 import OutRule, checkout_hint


class CheckoutStartField(ConfigField):
    def value(self, value, *, for_profile: bool = False) -> int:
        start = super().value(value, for_profile=for_profile)
        if checkout_hint(start, SLOTS_PER_VISIT, OutRule.DOUBLE) is None:
            raise ValueError(f"{start} ist mit bis zu drei Darts im Double Out nicht lösbar")
        return start


def rules(config):
    return CheckoutTrainingRules(
        config, starting_score=lambda *_: config.checkout_start, max_visits=1,
    )


SPEC = replace(
    FINISH_170,
    rules_version="checkout-training-v1", name="Checkout Training", form_id="checkout-training",
    fields=(CheckoutStartField("checkout_start", "Startwert (lösbarer Checkout)", 170, minimum=2, maximum=170),
            *FINISH_170.fields),
    rules=rules, summary=("checkout_start", "attempts"),
    help_sections=(
        ("Ablauf", "Jeder Versuch beginnt bei {checkout_start} und dauert genau eine Aufnahme."),
        *FINISH_170.help_sections[1:],
    ),
    help_example=("Bei Startwert 40 ist D20 ein Erfolg. T20 überwirft den Rest.",),
)
