def handle(ctx, route, req):
    if route == "create":
        return create(ctx, req)
    if route == "history":
        return history(ctx, req)
    ctx.fail(404, "unknown route")


def create(ctx, req):
    item = {"product_id": req["product_id"], "quantity": req["quantity"]}
    stock = ctx.call("inventory", "check", item)
    if not stock["available"]:
        ctx.log("info", "order refused: out of stock", product_id=req["product_id"])
        return {"status": "out_of_stock", "total": 0}
    quote = ctx.call("pricing", "quote", dict(item, coupon=req.get("coupon")))
    total = round(quote["total"] + 0.0, 2)
    payment = take_payment(ctx, total)
    save_order(ctx, req, total, payment)
    return {"status": "created", "total": total, "payment": payment}


def take_payment(ctx, total):
    try:
        ctx.external("paygate", {"amount": total})
        return "captured"
    except ctx.ExternalError as error:
        if ctx.config("payment_fallback_enabled"):
            ctx.log("warn", "payment queued for later capture", dependency="paygate")
            return "queued"
        ctx.log("error", "payment provider call failed", dependency="paygate", reason=str(error))
        ctx.fail(502, "payment provider unavailable")


def save_order(ctx, req, total, payment):
    with ctx.connection() as db:
        db.execute(
            "INSERT INTO orders (customer_id, product_id, quantity, total, payment) VALUES (?, ?, ?, ?, ?)",
            (req["customer_id"], req["product_id"], req["quantity"], total, payment),
        )


def history(ctx, req):
    with ctx.connection() as db:
        rows = db.execute(
            "SELECT id, total FROM orders WHERE customer_id = ? ORDER BY total DESC LIMIT 10",
            (req["customer_id"],),
        )
    return {"orders": [{"id": row[0], "total": row[1]} for row in rows]}
