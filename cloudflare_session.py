from flask import has_request_context, request
from flask.sessions import SecureCookieSessionInterface
from itsdangerous import URLSafeTimedSerializer


class CloudflareSessionInterface(SecureCookieSessionInterface):
    def __init__(self):
        super().__init__()
        self._secret_key = None

    def open_session(self, app, flask_request):
        worker_env = flask_request.environ.get("workers.env")
        secret_key = getattr(worker_env, "SECRET_KEY", None)
        if not secret_key:
            raise RuntimeError(
                "Set the Cloudflare Worker secret SECRET_KEY before serving requests."
            )
        self._secret_key = str(secret_key)
        return super().open_session(app, flask_request)

    def get_signing_serializer(self, app):
        secret_key = self._secret_key
        if not secret_key and not has_request_context():
            return super().get_signing_serializer(app)
        if not secret_key:
            worker_env = request.environ.get("workers.env")
            secret_key = getattr(worker_env, "SECRET_KEY", None)
            if not secret_key:
                raise RuntimeError(
                    "Set the Cloudflare Worker secret SECRET_KEY before serving requests."
                )
            self._secret_key = str(secret_key)
        fallback_keys = app.config.get("SECRET_KEY_FALLBACKS") or []
        keys = [secret_key, *fallback_keys]
        return URLSafeTimedSerializer(
            keys,
            salt=self.salt,
            serializer=self.serializer,
            signer_kwargs={
                "key_derivation": self.key_derivation,
                "digest_method": self.digest_method,
            },
        )
