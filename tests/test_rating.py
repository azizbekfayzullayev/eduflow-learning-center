from app.services import calculate_test_score_from_percentage, clamp, get_status_label


def test_test_score_ranges():
    assert calculate_test_score_from_percentage(95) == 25
    assert calculate_test_score_from_percentage(88) == 20
    assert calculate_test_score_from_percentage(75) == 15
    assert calculate_test_score_from_percentage(61) == 10
    assert calculate_test_score_from_percentage(40) == 5


def test_status_labels():
    assert get_status_label(95) == "Excellent"
    assert get_status_label(80) == "Good"
    assert get_status_label(65) == "Satisfactory"
    assert get_status_label(50) == "Needs attention"


def test_clamp_bounds():
    assert clamp(140, 0, 100) == 100
    assert clamp(-4, 0, 30) == 0
    assert clamp(12.6, 0, 30) == 13
