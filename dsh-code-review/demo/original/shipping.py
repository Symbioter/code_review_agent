def shipping_cost(weight_kg, express=False):
    if weight_kg <= 0:
        raise ValueError("weight must be positive")
    cost = 8.0 + 2.5 * weight_kg
    return cost * 2 if express else cost


def format_price(amount):
    return f"¥{amount:.2f}"
