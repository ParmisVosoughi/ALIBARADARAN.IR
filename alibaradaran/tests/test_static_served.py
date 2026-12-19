def test_static_files_served_from_source_without_collectstatic(client):
    """بعد از آپدیت، حتی بدون collectstatic فایل‌های جدید static باید سرو شوند."""
    for path in ("/static/upload_exam_v2.css", "/static/js/upload_exam_upload.js"):
        r = client.get(path)
        assert r.status_code == 200, path
