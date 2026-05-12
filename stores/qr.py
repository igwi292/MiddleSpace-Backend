from django.conf import settings
from django.urls import reverse

from stores.models import Store, StoreQRCode


def build_store_public_url(store: Store) -> str:
    return f'{settings.PUBLIC_BASE_URL.rstrip("/")}/s/{store.slug}'


def get_store_qr(store: Store) -> StoreQRCode:
    qr, _ = StoreQRCode.objects.get_or_create(store=store)
    return qr


def build_qr_redirect_url(qr: StoreQRCode, request=None) -> str:
    path = reverse('store-qr-redirect', args=[qr.token])
    base_url = settings.QR_REDIRECT_BASE_URL.strip()
    if base_url:
        return f'{base_url.rstrip("/")}{path}'
    if request is not None:
        return request.build_absolute_uri(path)
    return f'{settings.PUBLIC_BASE_URL.rstrip("/")}{path}'
