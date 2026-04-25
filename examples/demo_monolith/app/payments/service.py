from app.common.config import PAYMENT_PROVIDER
from app.users.service import UserService


class PaymentService:
    def __init__(self) -> None:
        self.users = UserService()

    def charge(self, user_name: str, amount: int) -> dict:
        user = self.users.create_user(user_name)
        return {"provider": PAYMENT_PROVIDER, "user": user["id"], "amount": amount, "status": "paid"}
