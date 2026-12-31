"""Issue training bearer headers for API tests. No network."""
from app.auth import issue_token

def auth(user_id: str = "pm-alpha") -> dict[str, str]:
    return {"Authorization": f"Bearer {issue_token(user_id)}"}
