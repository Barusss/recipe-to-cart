from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction


def format_quantity(value):
    if value is None:
        return ""
    amount = Fraction(value)
    with localcontext() as context:
        context.prec = 28
        decimal_value = (
            Decimal(amount.numerator) / Decimal(amount.denominator)
        ).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return format(decimal_value.normalize(), "f")
