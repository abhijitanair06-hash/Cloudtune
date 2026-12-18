from email.message import EmailMessage

from app.core import email as recovery_email


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.message = None
        self.started_tls = False
        self.logged_in = None
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def ehlo(self):
        return None

    def starttls(self):
        self.started_tls = True

    def login(self, username, password):
        self.logged_in = (username, password)

    def send_message(self, message):
        self.message = message


def configure_mail(monkeypatch):
    monkeypatch.setattr(recovery_email.settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(recovery_email.settings, "smtp_port", 587)
    monkeypatch.setattr(recovery_email.settings, "smtp_username", "cloudtune")
    monkeypatch.setattr(recovery_email.settings, "smtp_password", "test-only-secret")
    monkeypatch.setattr(recovery_email.settings, "smtp_from_email", "music@example.test")
    monkeypatch.setattr(recovery_email.settings, "smtp_starttls", True)
    monkeypatch.setattr(recovery_email.settings, "smtp_use_ssl", False)
    monkeypatch.setattr(recovery_email.settings, "public_app_url", "https://music.example.test")


def test_mailer_is_disabled_when_any_required_setting_is_missing(monkeypatch):
    configure_mail(monkeypatch)
    assert recovery_email.password_recovery_is_configured()
    monkeypatch.setattr(recovery_email.settings, "smtp_password", "")
    assert not recovery_email.password_recovery_is_configured()


def test_starttls_email_uses_fragment_link_and_authenticated_smtp(monkeypatch):
    configure_mail(monkeypatch)
    FakeSMTP.instances.clear()
    monkeypatch.setattr(recovery_email.smtplib, "SMTP", FakeSMTP)

    recovery_email.send_password_recovery_email(
        "owner@example.test",
        "high-entropy-token",
    )

    server = FakeSMTP.instances[-1]
    assert server.started_tls
    assert server.logged_in == ("cloudtune", "test-only-secret")
    assert isinstance(server.message, EmailMessage)
    assert server.message["To"] == "owner@example.test"
    assert server.message["From"] == "music@example.test"
    assert "https://music.example.test/#password_reset=high-entropy-token" in server.message.get_content()


def test_ssl_transport_uses_smtp_ssl(monkeypatch):
    configure_mail(monkeypatch)
    monkeypatch.setattr(recovery_email.settings, "smtp_starttls", False)
    monkeypatch.setattr(recovery_email.settings, "smtp_use_ssl", True)
    FakeSMTP.instances.clear()
    monkeypatch.setattr(recovery_email.smtplib, "SMTP_SSL", FakeSMTP)

    recovery_email.send_password_recovery_email("owner@example.test", "token")

    server = FakeSMTP.instances[-1]
    assert server.logged_in == ("cloudtune", "test-only-secret")
    assert not server.started_tls
