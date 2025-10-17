import json
import requests
import pytest
import logging

# Use a module logger; avoid writing to files in unit tests so pytest can capture logs
BASE_URL = "http://localhost.com:8000"
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

class DummyResponse:
    """Minimal stand-in for requests.Response for testing."""

    def __init__(self, status_code, json_data):
        self.status_code = status_code
        self._json = json_data
        self.text = json.dumps(json_data)
        logger.debug("DummyResponse created: status=%s json=%s", status_code, json_data)
        
    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            logger.error("Raising HTTPError for status %s", self.status_code)
            # Create the exception and attach the response dynamically to avoid
            # type-checker complaints about DummyResponse not being a real
            # requests.Response subclass. Runtime callers can still inspect
            # the `.response` attribute.
            exc = requests.HTTPError(f"{self.status_code} Error")
            exc.response = self
            raise exc


def post_success(url, json=None, **kwargs):
    # basic assertion that the right endpoint and payload are used
    logger.info("post_success called with url=%s json=%s", url, json)
    assert url.endswith('/api/login')
    assert json == {'username': 'alice', 'password': 'secret'}
    return DummyResponse(200, {'token': 'jwt-token-123'})


def post_unauthorized(url, json=None, **kwargs):
    logger.info("post_unauthorized called with url=%s json=%s", url, json)
    assert url.endswith('/api/login')
    return DummyResponse(401, {'error': 'Invalid credentials'})


def post_server_error(url, json=None, **kwargs):
    logger.info("post_server_error called with url=%s json=%s", url, json)
    assert url.endswith('/api/login')
    return DummyResponse(500, {'error': 'Server error'})


def authenticate(username, password):
    """Example client function that calls the /api/login endpoint.

    This mirrors the endpoint contract in the spec and is used by the tests
    to validate both success and error handling.
    """
    logger.debug("POST %s with username=%s", BASE_URL + '/api/login', username)
    resp = requests.post(BASE_URL + '/api/login', json={'username': username, 'password': password})
    logger.info("Response Code: %s", resp.status_code)
    # Safely attempt to parse JSON for logging; some error responses may not be JSON
    try:
        resp_json = resp.json()
        logger.info("Response JSON: %s", resp_json)
    except ValueError:
        resp_json = None
        logger.warning("Response body not JSON: %s", getattr(resp, 'text', '<no body>'))

    if resp.status_code == 200:
        return resp_json
    elif resp.status_code == 401:
        # API returns a JSON error message per the spec
        error_msg = resp_json.get('error', 'Unauthorized') if resp_json else 'Unauthorized'
        logger.warning("Authentication failed for %s: %s", username, error_msg)
        raise ValueError(error_msg)
    else:
        # Any other status should surface as an HTTP error
        logger.error("Unexpected status %s for %s", resp.status_code, username)
        resp.raise_for_status()


def test_login_success(monkeypatch):
    monkeypatch.setattr(requests, 'post', post_success)
    result = authenticate('alice', 'secret')
    assert isinstance(result, dict)
    assert 'token' in result
    assert result['token'] == 'jwt-token-123'


def test_login_invalid_credentials(monkeypatch):
    monkeypatch.setattr(requests, 'post', post_unauthorized)
    with pytest.raises(ValueError) as exc:
        authenticate('bob', 'wrong')
    assert 'Invalid credentials' in str(exc.value)


def test_login_server_error_raises_http_error(monkeypatch):
    monkeypatch.setattr(requests, 'post', post_server_error)
    with pytest.raises(requests.HTTPError):
        authenticate('any', 'any')
