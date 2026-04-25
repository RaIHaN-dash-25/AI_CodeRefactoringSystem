from app.users.service import UserService


class NotificationService:
    def __init__(self) -> None:
        self.users = UserService()

    def send_receipt(self, user_name: str) -> str:
        user = self.users.create_user(user_name)
        return f"receipt-sent:{user['id']}"
