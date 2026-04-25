from app.common.utils import slugify


class UserService:
    def create_user(self, name: str) -> dict:
        return {"id": slugify(name), "name": name}
