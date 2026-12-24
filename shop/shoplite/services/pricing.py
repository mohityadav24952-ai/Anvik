def handle(ctx, route, req):
    if route == "quote":
        return quote(ctx, req)
    ctx.fail(404, "unknown route")


def quote(ctx, req):
    unit_price = product_price(ctx, req["product_id"])
    subtotal = unit_price * req["quantity"]
    percent = coupon_percent(ctx, req.get("coupon"))
    discounted = subtotal * (1 - percent / 100)
    taxed = discounted * (1 + ctx.config("tax_rate"))
    total = round(taxed * exchange_rate(ctx), 2)
    return {"total": total, "currency": "INR"}


def product_price(ctx, product_id):
    key = "price:" + str(product_id)
    cached = ctx.cache_get(key)
    if cached is not None:
        return cached
    with ctx.connection() as db:
        rows = db.execute("SELECT price FROM products WHERE id = ?", (product_id,))
    if not rows:
        ctx.fail(404, "unknown product")
    ctx.cache_put(key, rows[0][0], size_kb=700)
    return rows[0][0]


def coupon_percent(ctx, coupon):
    if coupon is None:
        return 0
    code = coupon.strip().upper()
    with ctx.connection() as db:
        rows = db.execute("SELECT percent FROM coupons WHERE code = ?", (code,))
    return rows[0][0] if rows else 0


def exchange_rate(ctx):
    if ctx.config("fx_fallback_enabled"):
        return 1.0
    try:
        return ctx.external("fx-rates", {"pair": "INR/INR"})["rate"]
    except ctx.ExternalError as error:
        ctx.log("error", "exchange rate lookup failed", dependency="fx-rates", reason=str(error))
        ctx.fail(502, "exchange rate unavailable")
