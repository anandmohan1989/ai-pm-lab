"""Fake personal data, planted on purpose so Stage 1 can measure how much the scrubber catches.

Every value is generated from a seed and made to look invalid on closer inspection:
emails use example.com (a domain reserved for examples), phone numbers start with 9 and are
random, PAN numbers follow the format but are random. No real person's data is used.
"""

import random
import string

KINDS = ["phone", "email", "upi_id", "card_last4", "full_address", "pan_number"]

_STREETS = ["MG Road", "Linking Road", "Park Street", "Anna Salai", "FC Road", "Civil Lines"]
_CITIES = [("Pune", "Maharashtra", "411"), ("Jaipur", "Rajasthan", "302"),
           ("Kochi", "Kerala", "682"), ("Lucknow", "Uttar Pradesh", "226")]


def fake_pii(kind: str, rng: random.Random, name: str = "Customer") -> str:
    first = name.split()[0].lower()
    if kind == "phone":
        return f"+91 9{rng.randint(100000000, 999999999)}"
    if kind == "email":
        return f"{first}.{rng.randint(10, 9999)}@example.com"
    if kind == "upi_id":
        return f"{first}{rng.randint(10, 999)}@okfakebank"
    if kind == "card_last4":
        return f"card ending {rng.randint(0, 9999):04d}"
    if kind == "full_address":
        city, state, pin = rng.choice(_CITIES)
        return f"Flat {rng.randint(1, 40)}{rng.choice('ABCD')}, {rng.choice(_STREETS)}, {city}, {state} {pin}{rng.randint(0, 999):03d}"
    if kind == "pan_number":
        letters = lambda k: "".join(rng.choice(string.ascii_uppercase) for _ in range(k))  # noqa: E731
        return f"{letters(3)}P{letters(1)}{rng.randint(1000, 9999)}{letters(1)}"
    raise ValueError(kind)


def fake_address(rng: random.Random) -> str:
    """A new shipping address for address-change scenarios."""
    return fake_pii("full_address", rng)
