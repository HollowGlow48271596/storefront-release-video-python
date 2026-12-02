from src.promo_service import publishable_status


def test_only_a_completed_clip_can_be_published():
    assert publishable_status({"data": {"state": "processing"}}) is False
    assert publishable_status({"data": {"state": "completed"}}) is True
