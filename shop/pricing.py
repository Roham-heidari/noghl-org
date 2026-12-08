"""Resolve the same product weight and price for display and purchase."""
from dataclasses import dataclass


@dataclass(frozen=True)
class PurchaseOptions:
    variants: tuple
    selected_variant: object
    price: int | None
    weight: int | None
    can_purchase: bool


def get_purchase_options(product):
    # Read .all() so catalog views can reuse their prefetched variants.
    configured = tuple(product.weight_variants.all())
    variants = tuple(sorted(
        (variant for variant in configured
         if variant.weight_grams > 0 and variant.price_toman > 0),
        key=lambda variant: variant.weight_grams,
    ))
    selected = next(
        (variant for variant in variants if variant.weight_grams == product.weight),
        variants[0] if variants else None,
    )
    price = selected.price_toman if selected else (
        product.unit_price if not configured and product.unit_price > 0 else None
    )
    weight = selected.weight_grams if selected else (product.weight or None)
    return PurchaseOptions(
        variants=variants, selected_variant=selected, price=price, weight=weight,
        can_purchase=product.is_in_stock and price is not None,
    )
