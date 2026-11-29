"""CV "đang dùng": bản được chọn, hoặc mới nhất còn file nếu chưa chọn; chọn lại đồng bộ cvFileUrl sang profile-service."""
import uuid
from datetime import datetime, timezone

import httpx
import pytest

from tests.conftest import auth
from tests.helpers import make_pdf
from tests.test_cv_enrichment_flow import CV_LINES, upload


@pytest.fixture
def mentee_id():
    return uuid.uuid4()


def _upload_cv(client, mentee_id) -> str:
    res = upload(client, mentee_id)
    assert res.status_code == 200, res.text
    return res.json()["cv"]["id"]


def _mine(client, user_id, role="MENTEE") -> list[dict]:
    res = client.get("/api/ai/cv/mine", headers=auth(user_id, role))
    assert res.status_code == 200, res.text
    return res.json()


def _active_ids(rows) -> list[str]:
    return [r["id"] for r in rows if r["active"]]


def _choose(client, user_id, cv_id, role="MENTEE"):
    return client.put(f"/api/ai/cv/{cv_id}/active", headers=auth(user_id, role))


def test_newest_cv_is_active_by_default(client, db, fake_profile, mentee_id):
    first = _upload_cv(client, mentee_id)
    second = _upload_cv(client, mentee_id)

    rows = _mine(client, mentee_id)
    assert [r["id"] for r in rows] == [second, first]          # mới nhất trước
    assert _active_ids(rows) == [second]


def test_choosing_an_older_cv_makes_it_active_and_points_the_profile_at_it(client, db, fake_profile, mentee_id):
    first = _upload_cv(client, mentee_id)
    second = _upload_cv(client, mentee_id)

    res = _choose(client, mentee_id, first)

    assert res.status_code == 200, res.text
    assert _active_ids(res.json()) == [first]
    assert _active_ids(_mine(client, mentee_id)) == [first]
    assert fake_profile.cv_files_set == [(mentee_id, f"/api/ai/cv/{first}/file")]
    assert second in [r["id"] for r in res.json()]


def test_choosing_is_idempotent_and_switchable(client, db, fake_profile, mentee_id):
    first = _upload_cv(client, mentee_id)
    second = _upload_cv(client, mentee_id)

    assert _active_ids(_choose(client, mentee_id, first).json()) == [first]
    assert _active_ids(_choose(client, mentee_id, first).json()) == [first]
    assert _active_ids(_choose(client, mentee_id, second).json()) == [second]


def test_uploading_a_new_cv_replaces_an_explicit_choice(client, db, fake_profile, mentee_id):
    first = _upload_cv(client, mentee_id)
    _upload_cv(client, mentee_id)
    _choose(client, mentee_id, first)

    newest = _upload_cv(client, mentee_id)

    assert _active_ids(_mine(client, mentee_id)) == [newest]


def test_deleting_the_active_cv_falls_back_to_the_newest_remaining(client, db, fake_profile, mentee_id):
    first = _upload_cv(client, mentee_id)
    second = _upload_cv(client, mentee_id)
    third = _upload_cv(client, mentee_id)
    _choose(client, mentee_id, second)

    assert client.delete(f"/api/ai/cv/{second}", headers=auth(mentee_id, "MENTEE")).status_code == 204

    assert _active_ids(_mine(client, mentee_id)) == [third]
    assert first in [r["id"] for r in _mine(client, mentee_id)]


def test_user_without_cvs_gets_an_empty_list(client, db, fake_profile, mentee_id):
    assert _mine(client, mentee_id) == []


def test_only_the_owner_can_choose(client, db, fake_profile, mentee_id):
    cv_id = _upload_cv(client, mentee_id)

    for who, role in ((uuid.uuid4(), "MENTEE"), (uuid.uuid4(), "MENTOR"), (uuid.uuid4(), "ADMIN")):
        res = _choose(client, who, cv_id, role)
        assert res.status_code == 403 and res.json()["error"]["code"] == "FORBIDDEN"
    assert fake_profile.cv_files_set == []


def test_unknown_cv_is_404(client, db, fake_profile, mentee_id):
    res = _choose(client, mentee_id, uuid.uuid4())
    assert res.status_code == 404 and res.json()["error"]["code"] == "CV_NOT_FOUND"


def test_expired_cv_cannot_be_chosen_and_is_never_the_default(client, db, fake_profile, mentee_id):
    from app.db import get_pool

    old = _upload_cv(client, mentee_id)
    new = _upload_cv(client, mentee_id)

    async def purge(cv_id):
        pool = await get_pool()
        await pool.execute("UPDATE cv_documents SET purged_at = $2 WHERE id = $1", uuid.UUID(cv_id), datetime.now(timezone.utc))

    client.portal.call(purge, new)  # CV mới nhất đã hết hạn lưu → bản còn file là bản đang dùng

    assert _active_ids(_mine(client, mentee_id)) == [old]
    res = _choose(client, mentee_id, new)
    assert res.status_code == 409 and res.json()["error"]["code"] == "CV_PURGED"


def test_profile_service_down_still_keeps_the_choice(client, db, fake_profile, mentee_id):
    first = _upload_cv(client, mentee_id)
    _upload_cv(client, mentee_id)
    fake_profile.set_cv_error = httpx.ConnectError("profile-service down")

    res = _choose(client, mentee_id, first)

    assert res.status_code == 200, res.text
    assert _active_ids(_mine(client, mentee_id)) == [first]
    assert fake_profile.cv_files_set == []


def test_mentor_can_choose_among_their_own_cvs(client, db, fake_profile, fake_mentoring):
    mentor_id = uuid.uuid4()
    res = client.post("/api/ai/cv/parse", files={"file": ("cv.pdf", make_pdf(CV_LINES), "application/pdf")},
                      data={"consentExternalAi": "false"}, headers=auth(mentor_id, "MENTOR"))
    assert res.status_code == 200, res.text
    cv_id = res.json()["id"]

    out = _choose(client, mentor_id, cv_id, "MENTOR")

    assert out.status_code == 200, out.text
    assert _active_ids(out.json()) == [cv_id]
    assert fake_profile.cv_files_set == [(mentor_id, f"/api/ai/cv/{cv_id}/file")]
