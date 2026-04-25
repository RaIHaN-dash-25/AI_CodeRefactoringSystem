from app.common.config import DB_NAME
from app.notifications.service import NotificationService
from app.payments.service import PaymentService
from app.users.service import UserService


class OrderService:
    def __init__(self) -> None:
        self.users = UserService()
        self.payments = PaymentService()
        self.notifications = NotificationService()

    def place_order(self, user_name: str, amount: int) -> dict:
        user = self.users.create_user(user_name)
        payment = self.payments.charge(user_name, amount)
        receipt = self.notifications.send_receipt(user_name)
        return {
            "db": DB_NAME,
            "user": user["id"],
            "payment": payment["status"],
            "receipt": receipt,
        }
