import pytest
from pydantic import ValidationError

from control.settings import Settings


@pytest.mark.parametrize("token", ["", "   "])
def test_empty_admin_token_refused(token):
    """Token rỗng thì "Authorization: Bearer " cũng qua được: không cho khởi động."""
    with pytest.raises(ValidationError, match="CONTROL_ADMIN_TOKEN"):
        Settings(database_url="x", control_admin_token=token, bootstrap_admin_email="a@b.vn",
                 signing_private_key="k", signing_public_keys=["p"])
