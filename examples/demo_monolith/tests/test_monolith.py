from app.orders.service import OrderService


def test_place_order():
    order = OrderService().place_order("Alice Example", 100)
    assert order["payment"] == "paid"
    assert order["receipt"].startswith("receipt-sent:")
