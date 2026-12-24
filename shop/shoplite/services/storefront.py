def handle(ctx, route, req):
    if route == "product_page":
        return product_page(ctx, req)
    if route == "checkout":
        return ctx.call("orders", "create", req)
    if route == "order_history":
        return ctx.call("orders", "history", req)
    ctx.fail(404, "unknown route")


def product_page(ctx, req):
    remember_session(ctx, req)
    quote = ctx.call("pricing", "quote", {"product_id": req["product_id"], "quantity": 1})
    stock = ctx.call("inventory", "check", {"product_id": req["product_id"], "quantity": 1})
    return {
        "product_id": req["product_id"],
        "price": quote["total"],
        "available": stock["available"],
    }


def remember_session(ctx, req):
    ctx.cache_put("session:" + str(req["customer_id"]), {"last": req["product_id"]}, size_kb=400)
