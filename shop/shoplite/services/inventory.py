def handle(ctx, route, req):
    if route == "check":
        return check(ctx, req)
    ctx.fail(404, "unknown route")


def check(ctx, req):
    with ctx.connection() as db:
        rows = db.execute(
            "SELECT SUM(units) FROM stock WHERE product_id = ?",
            (req["product_id"],),
        )
    units = rows[0][0] or 0
    return {"available": units >= req["quantity"], "units": units}
