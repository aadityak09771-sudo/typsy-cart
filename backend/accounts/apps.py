from django.apps import AppConfig


def auto_create_admin(sender, **kwargs):
    """
    Deprecated: Automatic superuser creation and credential modification
    during post_migrate has been disabled to protect existing admin accounts.
    """
    pass


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        # App initialization; automatic superuser modification during migrations is disabled
        pass
