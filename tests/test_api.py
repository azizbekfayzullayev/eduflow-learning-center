def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app"] == "EduFlow"


def test_root_redirects_to_dashboard(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in {302, 307}
    assert response.headers["location"] == "/dashboard"


def test_dashboard_api(client):
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert payload["students_count"] == 9
    assert payload["groups_count"] == 3
    assert float(payload["avg_rating"]) > 0


def test_student_rating_api(client):
    response = client.get("/api/student/1/rating")
    assert response.status_code == 200
    payload = response.json()
    assert payload["student"]
    assert 0 <= payload["total_score"] <= 100
    assert payload["status_label"] in {"Excellent", "Good", "Satisfactory", "Needs attention"}


def test_student_rating_api_404(client):
    response = client.get("/api/student/9999/rating")
    assert response.status_code == 404
    assert response.json()["detail"] == "Student not found"
