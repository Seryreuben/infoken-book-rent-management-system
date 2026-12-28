def test_api_docs_load(client):
    assert client.get("/api/docs/").status_code == 200
